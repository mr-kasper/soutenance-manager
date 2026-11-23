# Member 1 - Intelligent AI Features

Member 1 implements the AI analysis portion of the Soutenance Manager project.

## Responsibilities

- Extract text from uploaded thesis PDFs.
- Generate an academic summary with OpenRouter.
- Classify the thesis domain.
- Calculate semantic similarity between theses.
- Recommend professors for the jury.
- Record provider status and fallbacks.
- Provide reproducible tests and evaluation metrics.

## Architecture

| Feature | Primary implementation | Fallback |
|---|---|---|
| PDF summary | OpenRouter free model: `openrouter/free` | Extractive summary |
| Domain classification | OpenRouter JSON classification | Claimed domain plus `Other` |
| Thesis similarity | `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` | Jaccard bigram similarity |
| Jury recommendation | OpenRouter reasoning/specialty extraction | Professor keyword matching |

The implementation is in:

- [AI service](./backend/app/services/ai.py)
- [Jury AI service](./backend/app/services/jury_ai.py)
- [Student upload API](./backend/app/api/student.py)

## Configuration

Copy the environment example and add an OpenRouter API key:

```bash
cp backend/.env.example backend/.env
```

Configure:

```env
OPENROUTER_API_KEY="your-openrouter-api-key"
```

The provider is fixed to:

```text
openrouter/free
```

No Hugging Face or Gemini configuration is required.

## Installation

```bash
cd backend
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

The requirements include the OpenAI-compatible client and
`sentence-transformers`.

## Run

Start the backend:

```bash
cd backend
DATABASE_URL='sqlite:///./local.db' \
SECRET_KEY='local-development-secret' \
ALGORITHM='HS256' \
ACCESS_TOKEN_EXPIRE_MINUTES='30' \
CORS_ORIGINS='http://localhost:3000' \
.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

Start the frontend:

```bash
cd frontend
npm install
npm run dev
```

Open:

- Frontend: http://localhost:3000
- API: http://127.0.0.1:8000
- Swagger: http://127.0.0.1:8000/docs

## AI Runtime Status

Authenticated students can call:

```text
GET /api/v1/students/ai/status
```

The response identifies the provider and active result mode:

- `openrouter`
- `sentence-transformers`
- `fallback`
- `not_run`

## Domain Validation

A manager can confirm or correct a report domain:

```text
PATCH /api/v1/manager/reports/{report_id}/domain
Content-Type: application/json

{"domain":"IoT"}
```

Allowed domains:

- Web
- AI
- IoT
- Mobile
- Security
- Data Science
- Other

## Testing

Run Member 1 tests:

```bash
cd backend
PYTHONPATH=. .venv/bin/python -m unittest tests/test_ai_member1.py -v
```

The test suite covers:

- PDF text extraction
- Missing OpenRouter API key
- OpenRouter API errors
- Malformed model responses
- Extractive summary fallback
- Domain fallback normalization
- Similarity range
- Local embedding topic separation
- Jury reasoning extraction
- End-to-end summary fallback

## Evaluation Dataset

The labeled dataset is:

- [Evaluation data](./backend/tests/evaluation_data.json)

Run the evaluation:

```bash
cd backend
PYTHONPATH=. OPENROUTER_API_KEY='' \
.venv/bin/python tests/evaluate_member1.py
```

The generated report is:

- [Evaluation report](./backend/tests/evaluation_report.json)

Verified metrics:

- Domain accuracy: `1.0000`
- Summary keyword coverage: `87.50%`
- Sentence-transformer similarity MAE: `0.0647`
- Sample count: 6 labeled reports
- Similarity pair count: 3

## Browser Verification

Using the Alice student account:

1. Log in.
2. Open **New Request**.
3. Enter a title and select a domain.
4. Upload a PDF.
5. Open **My Requests**.
6. Verify:
   - AI summary
   - Domain confidence
   - Similarity score
   - AI provider label
   - PDF download link

For jury verification:

1. Log in as manager.
2. Open **Requests**.
3. Open the three-dot menu for a defense request.
4. Click **Accept**.
5. Inspect **AI Jury Suggestions** in the scheduling panel.

## Limitations

- `openrouter/free` provider selection and response format can change.
- Free models can return reasoning instead of direct JSON/content.
- The application cleans reasoning text and uses fallbacks rather than failing.
- Live provider metrics require a valid OpenRouter key and network access.
