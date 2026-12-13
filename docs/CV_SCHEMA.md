# CV schema (`app/cv.public.json`)

The agent answers **only** from this file, and the chat page takes the name, title, links and example
questions from it. The keys are in Spanish (that is how the agent's instructions refer to them); write the
values in whatever language your CV uses.

You don't have to write it by hand: `python -m app.cv_import your_cv.pdf` or the `/setup` page generate it
from a PDF (see the README). A complete fictional example is in [`examples/cv.example.json`](../examples/cv.example.json).

| Key | Type | Required | What goes there |
| :--- | :--- | :---: | :--- |
| `nombre` | string | yes | Full name. Shown in the chat header and the agent card. |
| `titulo_profesional` | string | | Headline, e.g. `Backend Engineer \| Python & Cloud`. Shown under the name. |
| `resumen` | string | | 2–4 sentence professional summary. |
| `contacto_publico` | object | | **Public URLs only** (`linkedin`, `github`, `sitio_web`, `portafolio`, any other key). Each one becomes a link in the header. Never email or phone. |
| `preguntas_sugeridas` | list of strings | | Up to 8 example questions shown as buttons. Include one the CV can't answer (e.g. salary) to show that the agent abstains. Generic questions are used if missing. |
| `experiencia` | list | one of these three | `organizacion`, `puesto`, `periodo`, `descripcion`, `logros` (list), `tecnologias` (list). |
| `proyectos` | list | one of these three | `nombre`, `descripcion`, `rol`, `tecnologias` (list), `url`, optional `demo`. |
| `formacion` | list | one of these three | `institucion`, `titulo`, `periodo`. |
| `publicaciones` | list | | `titulo`, `url`, `editorial`. |
| `habilidades` | object | | `tecnicas` (list), `blandas` (list). |
| `idiomas` | list | | `idioma`, `nivel`. |
| `certificaciones` | list | | `nombre`, `emisor`, `id`. |
| `disponibilidad` | string | | Availability, location preferences, etc. |

You can add any other key (`mentoria`, `premios`, `voluntariado`...): the agent reads the whole file.

## Privacy

- Everything in this file is public: anyone can ask the agent for it, and it is visible in your repository.
- The converter removes emails, phone numbers and fields such as address, date of birth or ID numbers, and
  keeps only URLs in `contacto_publico`. The test `test_cv_public_has_no_private_data` fails if an email or
  phone number is still in the file, so `pytest` catches it before you publish.
- Don't commit the PDF itself: it usually contains your email and phone. `*.pdf` is in `.gitignore`.
