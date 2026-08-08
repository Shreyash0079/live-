import requests
import json

from config import SARVAM_API_KEY, SARVAM_BASE_URL

headers = {
    "Authorization": f"Bearer {SARVAM_API_KEY}",
    "Content-Type": "application/json"
}


def chat_completion(messages: list, reasoning: str = "low", max_tokens: int = 4000) -> str:
    url = f"{SARVAM_BASE_URL}/v1/chat/completions"
    payload = {
        "model": "sarvam-30b",
        "messages": messages,
        "max_tokens": max_tokens,
    }
    if reasoning != "none":
        payload["reasoning_effort"] = reasoning

    response = requests.post(url, headers=headers, json=payload, timeout=60)
    if not response.ok:
        raise Exception(f"LLM Error {response.status_code}: {response.text}")

    message = response.json()["choices"][0]["message"]
    content = message.get("content") or message.get("reasoning_content") or ""
    if not content:
        raise Exception("LLM returned empty response")

    if "<think>" in content and "</think>" in content:
        content = content.split("</think>")[-1].strip()

    return content


def _extract_json(raw: str) -> dict:
    """Extract the last complete JSON object from an LLM response."""
    raw = raw.strip()
    if "<think>" in raw and "</think>" in raw:
        raw = raw.split("</think>")[-1].strip()
    if "```" in raw:
        for part in raw.split("```"):
            part = part.strip()
            if part.startswith("json"):
                part = part[4:].strip()
            if part.startswith("{"):
                raw = part
                break
    # Find the last complete { ... } block
    last_end = raw.rfind("}")
    if last_end == -1:
        raise ValueError("No JSON object found in LLM response")
    depth = 0
    start = -1
    for i in range(last_end, -1, -1):
        if raw[i] == "}":
            depth += 1
        elif raw[i] == "{":
            depth -= 1
            if depth == 0:
                start = i
                break
    if start == -1:
        raise ValueError("No complete JSON object found")
    return json.loads(raw[start:last_end + 1])


# ─── Symptom Triage ────────────────────────────────────────────────────────

def analyze_symptoms(symptom_text: str) -> dict:
    messages = [
        {
            "role": "system",
            "content": (
                "You are a medical triage assistant. "
                "Analyze the patient symptoms and respond ONLY with a JSON object in this exact structure:\n"
                '{"triage_level":"LOW|MEDIUM|HIGH","urgency_message":"...","possible_conditions":["..."],'
                '"recommended_action":"...","follow_up_questions":["...","..."],"summary":"..."}\n'
                "Do not diagnose. Do not prescribe. Output JSON only."
            )
        },
        {
            "role": "user",
            "content": f"Patient symptoms: {symptom_text}"
        }
    ]
    raw = chat_completion(messages, reasoning="low", max_tokens=4000)
    return _extract_json(raw)


# ─── Prescription Explanation ──────────────────────────────────────────────

def explain_prescription(ocr_text: str) -> dict:
    messages = [
        {
            "role": "system",
            "content": (
                "You are a medical document parser. Extract prescription info and return ONLY a JSON object.\n"
                "ALL values must be in ENGLISH only. No other language.\n"
                "Return this structure:\n"
                '{"patient_name":null,"doctor_name":null,"date":null,'
                '"medications":[{"name":"...","purpose":"...","dosage":"...","duration":"...","side_effects":"..."}],'
                '"instructions":["..."],"summary":"5-6 simple English sentences about the medicines and how to take them."}'
            )
        },
        {
            "role": "user",
            "content": "Prescription: Paracetamol 500mg twice daily for 5 days. Patient: Ramesh. Doctor: Dr. Sharma. Take after food."
        },
        {
            "role": "assistant",
            "content": (
                '{"patient_name":"Ramesh","doctor_name":"Dr. Sharma","date":null,'
                '"medications":[{"name":"Paracetamol 500mg","purpose":"Reduce fever and relieve pain",'
                '"dosage":"500mg twice daily","duration":"5 days","side_effects":"Safe when taken as directed. Do not take on empty stomach."}],'
                '"instructions":["Take after food"],'
                '"summary":"Dr. Sharma prescribed Paracetamol for Ramesh to reduce fever and pain. Take one tablet in the morning and one at night for 5 days. Always take after eating food. Do not exceed the prescribed dose. If symptoms worsen, visit your doctor."}'
            )
        },
        {
            "role": "user",
            "content": f"Prescription (respond in ENGLISH JSON only):\n{ocr_text}"
        }
    ]
    raw = chat_completion(messages, reasoning="none", max_tokens=4000)
    return _extract_json(raw)


# ─── Follow-up Answer ──────────────────────────────────────────────────────

def answer_followup(question: str, context: dict, context_type: str, history: list = []) -> str:
    if context_type == "triage":
        system_prompt = (
            f"You are a helpful medical assistant. The patient has been triaged:\n"
            f"- Level: {context.get('triage_level')}\n"
            f"- Summary: {context.get('summary')}\n"
            f"- Conditions: {', '.join(context.get('possible_conditions') or [])}\n"
            f"- Action: {context.get('recommended_action')}\n\n"
            "Answer the follow-up question in 3-5 simple sentences. Do not diagnose or prescribe."
        )
    else:
        meds = context.get('medications') or []
        med_names = ', '.join([m.get('name', '') for m in meds])
        system_prompt = (
            f"You are a helpful medical assistant. The patient has a prescription with: {med_names}.\n"
            f"Summary: {context.get('summary', '')}\n\n"
            "Answer the follow-up question in 3-5 simple sentences. Do not give new medical advice."
        )

    messages = [{"role": "system", "content": system_prompt}]
    for turn in history:
        messages.append({"role": "user", "content": turn["question"]})
        messages.append({"role": "assistant", "content": turn["answer"]})
    messages.append({"role": "user", "content": question})

    return chat_completion(messages, reasoning="none", max_tokens=600)
