from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import Response
from services.llm import explain_prescription, answer_followup
from services.sarvam import extract_text_from_image, translate_text, text_to_speech, speech_to_text
import asyncio
from concurrent.futures import ThreadPoolExecutor

router = APIRouter()
_executor = ThreadPoolExecutor(max_workers=8)


def _run(fn, *args):
    loop = asyncio.get_event_loop()
    return loop.run_in_executor(_executor, fn, *args)


@router.post("/analyze")
async def analyze_document(
    file: UploadFile = File(...),
    target_language: str = Form(default="en-IN")
):
    try:
        # Step 1: OCR
        file_bytes = await file.read()
        ocr_text = await _run(extract_text_from_image, file_bytes, file.filename or "document.jpg")

        if not ocr_text.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from document. Please upload a clearer image.")

        # Step 2: LLM always gets English — OCR text is usually English already
        explanation = await _run(explain_prescription, ocr_text)

        # Step 3: Translate to target language in parallel (skip if English)
        if not target_language.startswith("en"):
            summary = explanation.get("summary", "")
            instructions = explanation.get("instructions") or []
            medications = explanation.get("medications") or []

            # Build all translation tasks at once
            tasks = [_run(translate_text, summary, "en-IN", target_language)]
            tasks += [_run(translate_text, inst, "en-IN", target_language) for inst in instructions]
            tasks += [_run(translate_text, m.get("purpose", ""), "en-IN", target_language) for m in medications]
            tasks += [_run(translate_text, m.get("side_effects", ""), "en-IN", target_language) for m in medications]

            results = await asyncio.gather(*tasks, return_exceptions=True)

            # Assign back — gracefully fall back to English on any failure
            def safe(val, fallback):
                return val if isinstance(val, str) else fallback

            explanation["summary"] = safe(results[0], summary)

            offset = 1
            for i, inst in enumerate(instructions):
                instructions[i] = safe(results[offset + i], inst)
            offset += len(instructions)

            for i, med in enumerate(medications):
                med["purpose"] = safe(results[offset + i], med.get("purpose", ""))
            offset += len(medications)

            for i, med in enumerate(medications):
                med["side_effects"] = safe(results[offset + i], med.get("side_effects", ""))

            explanation["instructions"] = instructions
            explanation["medications"] = medications

        return {
            "ocr_text": ocr_text,
            "explanation": explanation,
            "target_language": target_language
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/speak-summary")
async def speak_summary(
    text: str = Form(...),
    language_code: str = Form(default="hi-IN"),
    speaker: str = Form(default="auto")
):
    try:
        audio_bytes = await _run(text_to_speech, text, language_code, speaker)
        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={"Content-Disposition": "inline; filename=summary.wav"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/followup")
async def document_followup(
    question_audio: UploadFile = File(None),
    question: str = Form(default=""),
    language_code: str = Form(default="en-IN"),
    prescription_context: str = Form(...),
    history: str = Form(default="[]")
):
    import json

    try:
        if question_audio and question_audio.filename:
            audio_bytes = await question_audio.read()
            stt_result = await _run(speech_to_text, audio_bytes, language_code)
            question_transcript = stt_result.get("transcript", "")
            detected_lang = stt_result.get("language_code", language_code) or language_code
        else:
            question_transcript = question
            detected_lang = language_code

        if not question_transcript.strip():
            raise HTTPException(status_code=400, detail="No question provided.")

        if not detected_lang.startswith("en"):
            question_en = await _run(translate_text, question_transcript, detected_lang, "en-IN")
        else:
            question_en = question_transcript

        context = json.loads(prescription_context)
        conv_history = json.loads(history)

        answer_en = await _run(answer_followup, question_en, context, "prescription", conv_history)

        if not detected_lang.startswith("en"):
            answer_translated = await _run(translate_text, answer_en, "en-IN", detected_lang)
        else:
            answer_translated = answer_en

        return {
            "question": question_transcript,
            "answer": answer_translated,
            "language_code": detected_lang,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
