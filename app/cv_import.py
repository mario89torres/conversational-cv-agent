"""Convierte un CV en PDF al formato de app/cv.public.json.

Uso (desde la raíz del repo):

    export GEMINI_API_KEY=...            # PowerShell: $env:GEMINI_API_KEY = "..."
    python -m app.cv_import mi_cv.pdf    # escribe app/cv.public.json

Gemini lee el PDF directamente (texto, columnas y tablas) y devuelve JSON con el esquema
de docs/CV_SCHEMA.md. Después, sin depender del modelo, este módulo:
- borra correos, teléfonos y campos de contacto privado (dirección, CURP, fecha de nacimiento...);
- deja en `contacto_publico` solo URLs;
- valida que haya al menos nombre y algo de experiencia, proyectos o formación.

Revisa siempre el JSON antes de publicarlo: el modelo puede resumir o equivocarse.
"""
import argparse
import asyncio
import base64
import json
import os
import re
import sys
from pathlib import Path

import httpx

MAX_PDF_BYTES = 15 * 1024 * 1024  # límite de datos en línea de Gemini (~20 MB) con margen

# Esquema esperado. Las claves están en español porque así las lee el agente;
# el contenido se deja en el idioma original del CV.
SCHEMA_EXAMPLE = {
    "version": "1.0",
    "nombre": "Nombre completo",
    "titulo_profesional": "Título o rol principal",
    "resumen": "Resumen profesional en 2-4 frases",
    "contacto_publico": {"linkedin": "https://...", "github": "https://...", "sitio_web": "https://..."},
    "experiencia": [{
        "organizacion": "Empresa", "puesto": "Cargo", "periodo": "2022 - Present",
        "descripcion": "Qué hacía", "logros": ["Logro con cifras si las hay"], "tecnologias": ["Python"],
    }],
    "proyectos": [{"nombre": "", "descripcion": "", "rol": "", "tecnologias": [], "url": ""}],
    "publicaciones": [{"titulo": "", "url": "", "editorial": ""}],
    "habilidades": {"tecnicas": [], "blandas": []},
    "formacion": [{"institucion": "", "titulo": "", "periodo": ""}],
    "idiomas": [{"idioma": "", "nivel": ""}],
    "certificaciones": [{"nombre": "", "emisor": "", "id": ""}],
    "disponibilidad": "",
}

EXTRACTION_PROMPT = f"""Convierte el CV adjunto en JSON con exactamente esta estructura:

{json.dumps(SCHEMA_EXAMPLE, ensure_ascii=False, indent=1)}

Reglas:
1. Copia la información tal como aparece en el CV. No inventes, no completes y no deduzcas nada.
2. Conserva el idioma original del CV en los valores; las claves van exactamente como en la estructura.
3. Conserva cifras, fechas, nombres de empresas y tecnologías tal cual.
4. Si una sección no aparece en el CV, usa una lista vacía, un objeto vacío o "" según corresponda.
5. En "contacto_publico" pon SOLO URLs públicas (LinkedIn, GitHub, portafolio, sitio web). Nunca correo, teléfono ni dirección.
6. No incluyas correo, teléfono, dirección, fecha de nacimiento, estado civil, nacionalidad, foto, CURP, RFC, NSS ni ningún número de identificación en ninguna parte.
7. Responde solo con el JSON."""

EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")
PHONE_RE = re.compile(r"\+?\(?\d[\d\s().-]{8,}\d")
URL_OR_DOI_RE = re.compile(r"https?://\S+|\b10\.\d{4,9}/\S+")
PRIVATE_KEYS = {
    "email", "correo", "correo_electronico", "mail", "telefono", "teléfono", "phone", "celular", "movil", "móvil",
    "whatsapp", "direccion", "dirección", "address", "domicilio", "fecha_nacimiento", "birthdate", "edad", "age",
    "estado_civil", "nacionalidad", "curp", "rfc", "nss", "dni", "pasaporte", "passport", "foto", "photo",
}


class ConversionError(Exception):
    pass


def _clean_text(text: str) -> str:
    """Quita correos y teléfonos de un texto sin tocar URLs ni DOIs."""
    text = EMAIL_RE.sub("", text)
    protected = {}

    def keep(m):
        key = f"\x00{len(protected)}\x00"
        protected[key] = m.group(0)
        return key

    text = URL_OR_DOI_RE.sub(keep, text)
    text = PHONE_RE.sub(lambda m: "" if len(re.sub(r"\D", "", m.group(0))) >= 10 else m.group(0), text)
    for key, value in protected.items():
        text = text.replace(key, value)
    return re.sub(r"[ \t]{2,}", " ", text).strip(" ,;|·-")


def scrub_pii(value):
    """Recorre el JSON y elimina datos de contacto privados. No depende del modelo."""
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if str(k).strip().lower() in PRIVATE_KEYS:
                continue
            if k == "contacto_publico" and isinstance(v, dict):
                out[k] = {ck: cv.strip() for ck, cv in v.items()
                          if isinstance(cv, str) and cv.strip().startswith(("http://", "https://"))
                          and str(ck).strip().lower() not in PRIVATE_KEYS}
                continue
            out[k] = scrub_pii(v)
        return out
    if isinstance(value, list):
        cleaned = [scrub_pii(v) for v in value]
        return [v for v in cleaned if v not in ("", None)]
    if isinstance(value, str):
        return _clean_text(value)
    return value


def normalize(cv) -> dict:
    """Valida el JSON del modelo, quita datos privados y rellena lo que falte."""
    if not isinstance(cv, dict):
        raise ConversionError("El modelo no devolvió un objeto JSON.")
    cv = scrub_pii(cv)
    name = cv.get("nombre")
    if not isinstance(name, str) or not name.strip():
        raise ConversionError("No se encontró el nombre en el CV. ¿El PDF es un CV con texto legible?")
    if not any(cv.get(k) for k in ("experiencia", "proyectos", "formacion")):
        raise ConversionError("No se encontró experiencia, proyectos ni formación en el CV.")
    for key, default in SCHEMA_EXAMPLE.items():
        if key not in cv:
            cv[key] = "" if isinstance(default, str) else type(default)()
    cv["version"] = cv.get("version") or "1.0"
    cv["nota"] = f"Public career profile for {name.strip()}. Private contact data removed automatically."
    return cv


def _parse_json(text: str):
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        return json.loads(text)
    except ValueError as e:
        raise ConversionError("El modelo devolvió JSON no válido. Intenta de nuevo.") from e


def _mock_cv() -> dict:
    """Respuesta fija para MOCK_LLM=1: permite probar el flujo sin gastar cuota."""
    path = Path(__file__).resolve().parent.parent / "examples" / "cv.example.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {"nombre": "Alex Example", "titulo_profesional": "Software Engineer",
            "experiencia": [{"organizacion": "Example Corp", "puesto": "Engineer", "periodo": "2020 - Present"}]}


async def pdf_to_cv(pdf: bytes, api_key: str | None = None, models: list[str] | None = None,
                    timeout: float = 90.0) -> dict:
    """Envía el PDF a Gemini y devuelve el CV ya limpio y validado."""
    if not pdf.startswith(b"%PDF"):
        raise ConversionError("El archivo no parece un PDF.")
    if len(pdf) > MAX_PDF_BYTES:
        raise ConversionError("El PDF pesa más de 15 MB. Exporta una versión más ligera.")
    if os.getenv("MOCK_LLM") == "1":
        return normalize(_mock_cv())

    api_key = api_key if api_key is not None else os.getenv("GEMINI_API_KEY", "")
    if not api_key:
        raise ConversionError("Falta GEMINI_API_KEY (consíguela gratis en Google AI Studio).")
    if models is None:
        models = [m.strip() for m in os.getenv("GEMINI_MODELS", "gemini-3.5-flash-lite").split(",") if m.strip()]

    payload = {
        "contents": [{"role": "user", "parts": [
            {"inline_data": {"mime_type": "application/pdf", "data": base64.b64encode(pdf).decode()}},
            {"text": EXTRACTION_PROMPT},
        ]}],
        "generationConfig": {"temperature": 0, "responseMimeType": "application/json", "maxOutputTokens": 8192},
    }
    headers = {"x-goog-api-key": api_key, "Content-Type": "application/json"}
    last = "sin intentos"
    async with httpx.AsyncClient(timeout=timeout) as client:
        for model in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            try:
                r = await client.post(url, headers=headers, json=payload)
            except httpx.HTTPError as e:
                last = f"{model}: {type(e).__name__}"
                continue
            if r.status_code != 200:
                last = f"{model}: HTTP {r.status_code}"
                continue
            parts = (r.json().get("candidates") or [{}])[0].get("content", {}).get("parts", [])
            text = "".join(p.get("text", "") for p in parts)
            if not text.strip():
                last = f"{model}: respuesta vacía"
                continue
            return normalize(_parse_json(text))
    raise ConversionError(f"No se pudo convertir el PDF ({last}).")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Convierte un CV en PDF a app/cv.public.json")
    parser.add_argument("pdf", type=Path, help="ruta del CV en PDF")
    parser.add_argument("-o", "--output", type=Path, default=Path(__file__).parent / "cv.public.json",
                        help="archivo de salida (por defecto app/cv.public.json)")
    args = parser.parse_args(argv)
    try:
        cv = asyncio.run(pdf_to_cv(args.pdf.read_bytes()))
    except (OSError, ConversionError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    args.output.write_text(json.dumps(cv, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Listo: {args.output} ({cv['nombre']}). Revísalo antes de publicarlo; luego corre `pytest`.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
