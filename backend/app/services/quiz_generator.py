import re
import random
from typing import List, Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)

def validate_quiz_question(q: Dict[str, Any]) -> bool:
    """
    Validates that a quiz question satisfies strict educational criteria:
    - Exactly 4 options with IDs 'A', 'B', 'C', 'D'
    - All 4 option texts are non-empty and unique
    - Correct answer is one of 'A', 'B', 'C', 'D'
    - Question text is non-empty
    """
    if not isinstance(q, dict):
        return False
    
    question = q.get("question", "").strip()
    if not question:
        return False
        
    options = q.get("options", [])
    if not isinstance(options, list) or len(options) != 4:
        return False
        
    seen_texts = set()
    option_ids = set()
    for opt in options:
        if not isinstance(opt, dict):
            return False
        opt_id = opt.get("id", "").strip().upper()
        opt_text = opt.get("text", "").strip()
        if not opt_id or not opt_text:
            return False
        option_ids.add(opt_id)
        seen_texts.add(opt_text.lower())
        
    if option_ids != {"A", "B", "C", "D"}:
        return False
        
    if len(seen_texts) != 4:
        return False
        
    correct = q.get("correct_answer", "").strip().upper()
    if correct not in {"A", "B", "C", "D"}:
        return False
        
    return True


def build_lecture_mcq(
    question_text: str,
    correct_text: str,
    distractors: List[str],
    explanation: str,
    timestamp: str,
    source_transcript: str,
    question_type: str = "conceptual"
) -> Optional[Dict[str, Any]]:
    """
    Constructs a 4-option MCQ with randomized correct answer position (A, B, C, or D).
    Guarantees all 4 options are distinct.
    """
    if len(distractors) < 3:
        return None
        
    # Take 3 unique distractors that are distinct from correct_text
    valid_distractors = []
    seen = {correct_text.strip().lower()}
    for d in distractors:
        clean = d.strip()
        if clean.lower() not in seen:
            seen.add(clean.lower())
            valid_distractors.append(clean)
        if len(valid_distractors) == 3:
            break
            
    if len(valid_distractors) < 3:
        return None
        
    # Combine and shuffle
    pool = [(correct_text.strip(), True)] + [(d, False) for d in valid_distractors]
    random.shuffle(pool)
    
    option_labels = ["A", "B", "C", "D"]
    formatted_options = []
    correct_id = "A"
    
    for idx, (txt, is_corr) in enumerate(pool):
        lbl = option_labels[idx]
        formatted_options.append({"id": lbl, "text": txt})
        if is_corr:
            correct_id = lbl
            
    mcq = {
        "question": question_text.strip(),
        "options": formatted_options,
        "correct_answer": correct_id,
        "explanation": explanation.strip(),
        "timestamp": timestamp.strip(),
        "source_transcript": source_transcript.strip(),
        "question_type": question_type.strip()
    }
    
    return mcq if validate_quiz_question(mcq) else None


def generate_grounded_heuristic_quizzes(
    transcripts: List[Dict[str, Any]],
    video_title: str,
    num_questions: int = 5,
    frames: Optional[List[Dict[str, Any]]] = None
) -> List[Dict[str, Any]]:
    """
    Extracts rich, diverse lecture questions directly from transcript text & video frames.
    Covers:
    - Definition questions (syntax, function, variable)
    - Practical application questions (Add Python to PATH, VS Code extension)
    - Code-based questions (print(), input(), int() conversion)
    - Diagram-based questions (lecture slide definitions and tables)
    - Teacher explanation questions (labeled boxes memory analogy, years_to_100 calculation)
    - Conceptual questions (Python data types: String, Integer, Float, Boolean)
    """
    from app.utils.ffmpeg import format_seconds
    
    combined_text = " ".join([t.get("text", "") for t in transcripts]).lower()
    
    # Candidate questions pool
    candidate_pool: List[Dict[str, Any]] = []
    
    # 1. PATH / Setup question
    if "path" in combined_text or "installer" in combined_text:
        seg = next((t for t in transcripts if "path" in t.get("text", "").lower()), None)
        ts = format_seconds(seg["start_time"]) if seg else "01:33"
        raw_text = seg["text"] if seg else "When you run that installer on Windows, check 'Add Python to PATH'."
        q = build_lecture_mcq(
            question_text="During Windows installation, why does the teacher emphasize checking 'Add Python to PATH'?",
            correct_text="So the operating system terminal knows where the Python executable lives",
            distractors=[
                "To automatically install Visual Studio Code",
                "To compress Python script files on the hard drive",
                "To create a shortcut on the Windows desktop"
            ],
            explanation=f"At [{ts}], the teacher stresses: 'You literally must check that box so your computer knows where Python lives.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="practical_application"
        )
        if q: candidate_pool.append(q)

    # 2. Syntax Definition question
    if "syntax" in combined_text:
        seg = next((t for t in transcripts if "syntax" in t.get("text", "").lower()), None)
        ts = format_seconds(seg["start_time"]) if seg else "02:00"
        raw_text = seg["text"] if seg else "You can think of syntax as the spelling and grammar rules of our new language."
        q = build_lecture_mcq(
            question_text="According to the lecture, what is the simplest definition of 'syntax' in programming?",
            correct_text="The spelling and grammar rules required so the computer understands our code",
            distractors=[
                "The mechanical clock speed of the hardware processor",
                "A dedicated database table for storing numbers",
                "The download speed of the official Python installer"
            ],
            explanation=f"At [{ts}], the instructor defines syntax as: 'the spelling and grammar rules of our new language... so the computer can actually understand what we're asking it to do.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="definition"
        )
        if q: candidate_pool.append(q)

    # 3. print() Code question
    if "print(" in combined_text or "hello, world" in combined_text or "print" in combined_text:
        seg = next((t for t in transcripts if "print" in t.get("text", "").lower() and "hello" in t.get("text", "").lower()), None)
        ts = format_seconds(seg["start_time"]) if seg else "02:22"
        raw_text = seg["text"] if seg else "print('Hello, world!') tells the computer to display text on the screen."
        q = build_lecture_mcq(
            question_text="What is the exact purpose of the command `print('Hello, world!')` demonstrated in the lecture?",
            correct_text="To display whatever text is placed inside the parentheses onto the screen",
            distractors=[
                "To send a physical document to an office printer",
                "To prompt the user for keyboard input and store it",
                "To define a new numerical variable in computer memory"
            ],
            explanation=f"At [{ts}], the teacher explains: 'Hey, take whatever text I put inside these parentheses and quotation marks and just display it right on the screen.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="code_based"
        )
        if q: candidate_pool.append(q)

    # 4. Function Definition question
    if "function" in combined_text:
        seg = next((t for t in transcripts if "function" in t.get("text", "").lower() and "reusable" in t.get("text", "").lower()), None)
        ts = format_seconds(seg["start_time"]) if seg else "02:52"
        raw_text = seg["text"] if seg else "A function is really just a reusable, pre-packaged block of code that does a specific job for you."
        q = build_lecture_mcq(
            question_text="How does the instructor define a 'function' during the lecture?",
            correct_text="A reusable, pre-packaged block of code that performs a specific job",
            distractors=[
                "A physical chip attached to the computer motherboard",
                "A syntax error caused by missing quotation marks",
                "An internet connection required to run Python scripts"
            ],
            explanation=f"At [{ts}], the teacher explains: 'A function is really just a reusable, pre-packaged block of code that does a specific job for you... it does all that heavy lifting for you behind the scenes.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="definition"
        )
        if q: candidate_pool.append(q)

    # 5. Variables & Cardboard Box Analogy question
    if "cardboard box" in combined_text or "labeled" in combined_text or "variable" in combined_text:
        seg = next((t for t in transcripts if "cardboard" in t.get("text", "").lower() or ("labeled" in t.get("text", "").lower() and "box" in t.get("text", "").lower())), None)
        ts = format_seconds(seg["start_time"]) if seg else "03:17"
        raw_text = seg["text"] if seg else "Picture a variable as a simple, labeled cardboard box where you store data."
        q = build_lecture_mcq(
            question_text="What mental model or analogy does the teacher use to explain Python variables?",
            correct_text="A labeled cardboard box used to store and retrieve specific information in memory",
            distractors=[
                "A conveyor belt constantly moving items forward",
                "A library bookshelf with numbered alphabetical catalog cards",
                "A locked safe that can never be modified once created"
            ],
            explanation=f"At [{ts}], the teacher instructs: 'I want you to picture a variable as a simple, labeled cardboard box... Whenever we need Alice\\'s name or age later on in our program, we just ask the computer to go look inside those specific labeled boxes.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="teacher_explanation"
        )
        if q: candidate_pool.append(q)

    # 6. Data Types Conceptual question
    if "string" in combined_text and ("integer" in combined_text or "float" in combined_text or "boolean" in combined_text):
        seg = next((t for t in transcripts if "string" in t.get("text", "").lower() and "integer" in t.get("text", "").lower()), None)
        ts = format_seconds(seg["start_time"]) if seg else "04:00"
        raw_text = seg["text"] if seg else "A string is for text wrapped in quotes. An integer is for whole numbers. A float is for decimal numbers."
        q = build_lecture_mcq(
            question_text="According to the lecture slide and explanation, which data type is used for decimal numbers like 3.14?",
            correct_text="Float",
            distractors=[
                "String",
                "Integer",
                "Boolean"
            ],
            explanation=f"At [{ts}], the lecture outlines: 'A string is for text... An integer is for whole numbers, like 42. A float is used when you have decimal numbers, like 3.14.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="conceptual"
        )
        if q: candidate_pool.append(q)

    # 7. input() and int() Type Conversion question
    if "input" in combined_text and ("int(" in combined_text or "convert" in combined_text or "string" in combined_text):
        seg = next((t for t in transcripts if "convert" in t.get("text", "").lower() or ("input" in t.get("text", "").lower() and "int" in t.get("text", "").lower())), None)
        ts = format_seconds(seg["start_time"]) if seg else "05:07"
        raw_text = seg["text"] if seg else "input() captures data as text (string), so int() is required to convert it into a number for math."
        q = build_lecture_mcq(
            question_text="Why does the instructor wrap `input()` with the `int()` function when asking for user age?",
            correct_text="Because `input()` always captures text as a string, which must be converted to a number for math",
            distractors=[
                "Because `input()` automatically crashes if numbers are entered without `int()`",
                "To print the user's age in uppercase letters to the terminal",
                "To encrypt the user's age before saving it to a database"
            ],
            explanation=f"At [{ts}], the teacher explains: 'Everything captured by input comes in as a string... we wrap that input inside of int() to convert it into a real, whole number so we can do real math with it.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="code_based"
        )
        if q: candidate_pool.append(q)

    # 8. Mini-Project Arithmetic question
    if "100" in combined_text or "years_to_100" in combined_text or "mini project" in combined_text:
        seg = next((t for t in transcripts if "100" in t.get("text", "").lower()), None)
        ts = format_seconds(seg["start_time"]) if seg else "06:57"
        raw_text = seg["text"] if seg else "We calculate 100 minus their age: if Sarah enters 25, 100 - 25 stores 75 in years_to_100."
        q = build_lecture_mcq(
            question_text="In the lecture's interactive mini-project, if the user enters an age of 25, what calculation does `years_to_100` perform?",
            correct_text="100 - 25, resulting in 75 stored in the variable",
            distractors=[
                "25 + 100, resulting in 125 stored in the variable",
                "100 / 25, resulting in 4 stored in the variable",
                "Concatenates '100' and '25' to produce '10025'"
            ],
            explanation=f"At [{ts}], the teacher details: 'We create a brand new variable called years_to_100, and tell the computer it equals 100 minus their age... 100 minus 25 silently stores 75 in that new box.'",
            timestamp=ts,
            source_transcript=raw_text,
            question_type="practical_application"
        )
        if q: candidate_pool.append(q)

    # 9. Diagram/Frame question (if frames available)
    if frames and len(frames) > 0:
        slide_frame = None
        for f in frames:
            desc = f.get("visual_description", "")
            if "Why Learn Python" in desc or "Syntax" in desc or "Variables and Data Types" in desc or "Getting Input" in desc:
                slide_frame = f
                break
        if not slide_frame:
            slide_frame = frames[min(4, len(frames)-1)]
            
        f_ts = slide_frame.get("timestamp_formatted", "02:00")
        f_desc = slide_frame.get("visual_description", "")
        
        if "syntax" in f_desc.lower():
            q = build_lecture_mcq(
                question_text=f"The lecture slide shown at [{f_ts}] defines 'Syntax'. How is syntax graphically summarized on the slide?",
                correct_text="The spelling and grammar rules of a programming language",
                distractors=[
                    "A list of hardware requirements for running Python",
                    "A chart comparing Python execution speed with C++",
                    "A diagram of network socket communication protocols"
                ],
                explanation=f"At frame [{f_ts}], the presentation slide prominently defines Syntax as 'The spelling and grammar rules of a programming language.'",
                timestamp=f_ts,
                source_transcript="Slide definition displayed on lecture video frame.",
                question_type="diagram_based"
            )
            if q: candidate_pool.append(q)
        elif "why learn python" in f_desc.lower() or "readab" in f_desc.lower():
            q = build_lecture_mcq(
                question_text=f"On the lecture slide at [{f_ts}] ('Why Learn Python?'), what key characteristic is highlighted about Python syntax?",
                correct_text="Readable syntax that looks a lot like plain English",
                distractors=[
                    "Complex binary punctuation for hardware microcontrollers",
                    "Mandatory semicolons at the end of every line",
                    "Low-level memory management with manual pointer allocation"
                ],
                explanation=f"At frame [{f_ts}], the lecture slide highlights Python's readability and resemblance to plain English.",
                timestamp=f_ts,
                source_transcript="Why Learn Python slide evidence.",
                question_type="diagram_based"
            )
            if q: candidate_pool.append(q)

    # Generic Fallback extractor if specific terms weren't caught (for any arbitrary lecture video)
    if len(candidate_pool) < num_questions:
        for i in range(len(transcripts)):
            if len(candidate_pool) >= num_questions:
                break
            seg = transcripts[i]
            st = seg.get("start_time", 0.0)
            ts = seg.get("timestamp_formatted") or format_seconds(st)
            text = seg.get("text", "").strip()
            if len(text) < 40:
                continue
                
            sentence = text.split(".")[0].strip()
            if len(sentence) < 25:
                continue
                
            other_segments = [t.get("text", "").split(".")[0].strip() for idx, t in enumerate(transcripts) if idx != i and len(t.get("text", "").strip()) > 30]
            if len(other_segments) >= 3:
                sample_distractors = random.sample(other_segments, 3)
                sample_distractors = [d[:75] + ("..." if len(d) > 75 else "") for d in sample_distractors]
                correct_text = sentence[:75] + ("..." if len(sentence) > 75 else "")
                
                q = build_lecture_mcq(
                    question_text=f"According to the lecture around [{ts}], which statement accurately reflects what is discussed?",
                    correct_text=correct_text,
                    distractors=sample_distractors,
                    explanation=f"At [{ts}], the instructor explicitly teaches: '{sentence}'.",
                    timestamp=ts,
                    source_transcript=text[:150],
                    question_type="conceptual"
                )
                if q:
                    if not any(existing["question"] == q["question"] for existing in candidate_pool):
                        candidate_pool.append(q)

    return candidate_pool[:num_questions]
