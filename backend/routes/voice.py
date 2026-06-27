from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from fastapi.responses import Response
from services.sarvam import speech_to_text, text_to_speech, translate_text, detect_language
from services.llm import analyze_symptoms
import asyncio
from concurrent.futures import ThreadPoolExecutor

router = APIRouter()
_executor = ThreadPoolExecutor(max_workers=8)


def _run(fn, *args):
    """Run a blocking function in the thread pool."""
    loop = asyncio.get_event_loop()
    return loop.run_in_executor(_executor, fn, *args)


# ─── Speech to Text ────────────────────────────────────────────────────────

@router.post("/transcribe")
async def transcribe_audio(
    audio: UploadFile = File(...),
    language_code: str = Form(default="unknown")
):
    try:
        audio_bytes = await audio.read()
        result = await _run(speech_to_text, audio_bytes, language_code)
        return {
            "transcript": result.get("transcript", ""),
            "detected_language": result.get("language_code", "en-IN")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Full Voice Triage Pipeline ────────────────────────────────────────────

@router.post("/triage")
async def voice_triage(
    audio: UploadFile = File(...),
    language_code: str = Form(default="unknown")
):
    try:
        # Step 1: STT
        audio_bytes = await audio.read()
        stt_result = await _run(speech_to_text, audio_bytes, language_code)
        transcript = stt_result.get("transcript", "")
        detected_lang = stt_result.get("language_code", "en-IN") or "en-IN"

        if not transcript.strip():
            raise HTTPException(status_code=400, detail="Could not transcribe audio. Please speak clearly and try again.")

        # Step 2: Translate to English for LLM (if needed)
        if not detected_lang.startswith("en"):
            text_for_llm = await _run(translate_text, transcript, detected_lang, "en-IN")
        else:
            text_for_llm = transcript

        # Step 3: LLM triage
        triage_result = await _run(analyze_symptoms, text_for_llm)

        # Step 4: Translate all fields back in PARALLEL
        if not detected_lang.startswith("en"):
            fields = [
                triage_result.get("summary", ""),
                triage_result.get("urgency_message", ""),
                triage_result.get("recommended_action", ""),
            ]
            conditions = triage_result.get("possible_conditions", [])
            questions = triage_result.get("follow_up_questions", [])

            # Run all translations concurrently
            tasks = [_run(translate_text, f, "en-IN", detected_lang) for f in fields]
            tasks += [_run(translate_text, c, "en-IN", detected_lang) for c in conditions]
            tasks += [_run(translate_text, q, "en-IN", detected_lang) for q in questions]

            results = await asyncio.gather(*tasks)

            triage_result["summary"] = results[0]
            triage_result["urgency_message"] = results[1]
            triage_result["recommended_action"] = results[2]
            triage_result["possible_conditions"] = list(results[3:3 + len(conditions)])
            triage_result["follow_up_questions"] = list(results[3 + len(conditions):])

        return {
            "transcript": transcript,
            "detected_language": detected_lang,
            "triage": triage_result,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Text to Speech ────────────────────────────────────────────────────────

@router.post("/speak")
async def speak_text(
    text: str = Form(...),
    language_code: str = Form(default="hi-IN"),
    speaker: str = Form(default="auto")
):
    try:
        audio_bytes = await _run(text_to_speech, text, language_code, speaker)
        return Response(
            content=audio_bytes,
            media_type="audio/wav",
            headers={"Content-Disposition": "inline; filename=response.wav"}
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ─── Follow-up Chat ────────────────────────────────────────────────────────

@router.post("/followup")
async def voice_followup(
    question_audio: UploadFile = File(None),
    question_text: str = Form(default=""),
    language_code: str = Form(default="en-IN"),
    triage_context: str = Form(...),
    history: str = Form(default="[]")
):
    import json
    from services.llm import answer_followup

    try:
        if question_audio and question_audio.filename:
            audio_bytes = await question_audio.read()
            stt_result = await _run(speech_to_text, audio_bytes, language_code)
            raw_question = stt_result.get("transcript", "")
            detected_lang = stt_result.get("language_code", language_code) or language_code
        else:
            raw_question = question_text
            detected_lang = language_code

        if not raw_question.strip():
            raise HTTPException(status_code=400, detail="No question provided.")

        if not detected_lang.startswith("en"):
            question_en = await _run(translate_text, raw_question, detected_lang, "en-IN")
        else:
            question_en = raw_question

        context = json.loads(triage_context)
        conv_history = json.loads(history)

        answer_en = await _run(answer_followup, question_en, context, "triage", conv_history)

        if not detected_lang.startswith("en"):
            answer_translated = await _run(translate_text, answer_en, "en-IN", detected_lang)
        else:
            answer_translated = answer_en

        return {
            "question": raw_question,
            "answer": answer_translated,
            "detected_language": detected_lang,
        }

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
