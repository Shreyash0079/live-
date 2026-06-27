# Swasthya Setu on Hugging Face Spaces

A multilingual AI-powered health bridge that lets patients speak their symptoms in **Hindi, Marathi, Tamil, Telugu, Kannada, Gujarati, Bengali, Malayalam, Punjabi, or English** — and receive clear, spoken medical guidance without needing to read or write English.

## Features

- **Voice Symptom Assistant**: Speak symptoms in any Indian language → get triage guidance, urgency level, and next steps spoken back
- **Medical Document Analyzer**: Upload prescriptions or discharge summaries → get plain-language breakdown of every medicine, dosage, and instruction  
- **Medical FAQ Search**: Ask health questions in any language → get AI-generated answers from curated medical knowledge

## Demo

Try it out directly on Hugging Face Spaces!

## How to Use

1. **Voice Symptom Check**: Go to `/pages/voice.html` and use your microphone to describe symptoms
2. **Document Analysis**: Go to `/pages/document.html` and upload a prescription or medical document
3. **FAQ Search**: On the homepage, type any health question in your language and get instant answers

## Tech Stack

- **Backend**: FastAPI, Uvicorn
- **AI APIs**: Sarvam AI (STT, TTS, Translation, LLM), Mistral AI (OCR + Embeddings)
- **Vector DB**: ChromaDB for semantic FAQ search
- **Voice Processing**: Web Audio API, MediaRecorder
- **Container**: Docker (deployed on Hugging Face Spaces)

## Deployment

This app is deployed on [Hugging Face Spaces](https://huggingface.co/spaces). The Docker container:
- Installs Tesseract OCR for offline fallback
- Exposes port `7860`
- Runs Uvicorn with the FastAPI backend
- Serves the static HTML/JS frontend

## Environment Variables

Required secrets (set via Hugging Face Space settings):

| Variable | Purpose |
|----------|---------|
| `SARVAM_API_KEY` | Sarvam AI API (STT, TTS, Translation, LLM) |
| `MISTRAL_API_KEY` | Mistral AI API (OCR + Embeddings) |
| `SARVAM_BASE_URL` | *(optional)* Sarvam API base URL |

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `POST /api/voice/transcribe` | Speech-to-text |
| `POST /api/voice/triage` | Full voice triage pipeline |
| `POST /api/voice/speak` | Text-to-speech |
| `POST /api/document/analyze` | Document OCR + analysis |
| `POST /api/faq/search` | Semantic FAQ search |
| `GET /health` | Health check |

## Disclaimer

> **Swasthya Setu is a triage and information tool only.** It does NOT diagnose, prescribe, or replace professional medical advice. Always consult a qualified doctor for medical decisions. In case of emergency, call **108** (India) or your local emergency number immediately.

---

<p align="center">
  <strong>Built with ❤️ for Bharat</strong><br>
  <em>स्वास्थ्य सेतु — Health Bridge</em>
</p>
