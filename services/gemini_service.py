"""Calls to Gemini for scoring and model answers.

Every call goes through _generate. A failure (invalid API key, quota, timeout,
an empty or unusable reply) raises AIServiceError; nothing returns an error
as text, so a failure can never be shown as feedback. The endpoints turn
AIServiceError into a plain message for the student (utils/api_errors.py).
"""
import json
import logging
import re

from google import genai
from google.genai import types

from config import Config
from utils.api_errors import AIServiceError

log = logging.getLogger(__name__)

MODEL = "gemini-2.5-flash"


def _is_busy(exc):
    """Rate limit or quota (HTTP 429, RESOURCE_EXHAUSTED)."""
    return getattr(exc, 'code', None) == 429 or 'RESOURCE_EXHAUSTED' in str(exc)


def _strip_fences(text):
    """Remove a ```json ... ``` wrapper around a JSON reply."""
    text = re.sub(r'^```(?:json)?\s*', '', text.strip())
    return re.sub(r'\s*```$', '', text).strip()


class GeminiService:
    def __init__(self):
        self.client = genai.Client(api_key=Config.GEMINI_API_KEY)

    def _generate(self, contents):
        """The reply text of one Gemini call. Raises AIServiceError on any failure."""
        try:
            response = self.client.models.generate_content(model=MODEL, contents=contents)
            text = (response.text or '').strip()
        except Exception as e:
            raise AIServiceError(f'{type(e).__name__}: {e}', busy=_is_busy(e)) from e
        if not text:
            raise AIServiceError('Empty reply from Gemini')
        return text

    @staticmethod
    def _with_image(prompt, file):
        """A prompt plus an uploaded image (the Task 1 chart), as one multimodal message."""
        parts = [types.Part.from_text(text=prompt)]
        if file:
            file.seek(0)
            parts.append(types.Part.from_bytes(data=file.read(), mime_type=file.content_type))
        return types.Content(role="user", parts=parts)

    def check_ielts_writing_task2(self, question, answer):

        """
        Use Gemini to check IELTS Writing Task 2 answer
        """
        prompt = f"""
        Check this IELTS Writing Task 2 answer. Give feedback in very simple English. Each section should be maximum 90 words.
        
        Question: {question}
        
        Answer: {answer}
        
        Give scores and detailed feedback for each area:
        1. Task Response (0-9): Does it answer the question?
        2. Coherence and Cohesion (0-9): Is it well organized?
        3. Lexical Resource (0-9): Good vocabulary use?
        4. Grammatical Range and Accuracy (0-9): Grammar correct?
        
        Format like this:
        **Overall Band Score: X.X**
        
        **Task Response (X/9):** [Maximum 90 words of feedback in simple English]
        
        **Coherence and Cohesion (X/9):** [Maximum 90 words of feedback in simple English]
        
        **Lexical Resource (X/9):** [Maximum 90 words of feedback in simple English]
        
        **Grammar (X/9):** [Maximum 90 words of feedback in simple English]
        
        **Main Tips:** [Maximum 90 words of improvement tips in simple English]
        
        Use simple words and short sentences. Each section can be up to 90 words but use simple English only.
        """
        
        return self._generate(prompt)

    def generate_ielts_writing_task2_essay(self, topic, ideas="", num_paragraphs=3):
        """
        Generate a Band 9 IELTS Writing Task 2 essay.
        """
        prompt = f"""
        Act as an IELTS Band 9 Writing Expert. Write a high-scoring Band 9 essay for the following Task 2 topic.
        
        Topic: {topic}
        
        Optional Ideas to include: {ideas if ideas else "Use your own relevant ideas."}
        
        Structure Requirements:
        - Introduction
        - {num_paragraphs} Body Paragraphs (strictly follow this number)
        - Conclusion
        
        The essay should demonstrate:
        - Advanced vocabulary (Lexical Resource)
        - Complex grammatical structures (Grammatical Range & Accuracy)
        - Clear and logical organization (Coherence & Cohesion)
        - Full address of the task (Task Response)
        
        Format the output clearly with paragraph breaks. Do not include any meta-text or explanations, just the essay.
        """
        
        return self._generate(prompt)

    def check_ielts_writing_task1(self, question, answer, task_type='academic', image_file=None):
        """
        Use Gemini to check IELTS Writing Task 1 answer (Academic or General)
        Supports Multimodal input (Images) for charts/diagrams.
        """
        # Define Task 1 Specific Standards based on Cambridge/British Council
        standard_info = """
        IELTS Academic Writing Task 1 Requirements:
        - Time: Suggested 20 minutes
        - Length: Minimum 150 words
        - Content: Describe visual data (graph, chart, table, map, or diagram).
        - Objective: Factual, objective, and accurate.
        - Structure: Introduction (paraphrase), Overview (main trends), 2-3 body paragraphs (specific data).
        - Scoring focus: Task Achievement, Coherence and Cohesion, Lexical Resource, Grammatical Range and Accuracy.
        """

        prompt = f"""
        {standard_info}
        
        Evaluate this IELTS Academic Writing Task 1 Report based on the provided Question/Topic and Answer.
        If an image of the chart/diagram is provided, analyze it to verify the accuracy of the report's data.
        
        Question/Topic: {question}
        
        Answer: {answer}
        
        Evaluate each area (0-9):
        1. Task Achievement: Did they provide a clear overview and report main features accurately?
        2. Coherence and Cohesion: Is the organization logical and ideas linked effectively?
        3. Lexical Resource: Is there varied and appropriate vocabulary?
        4. Grammatical Range and Accuracy: Are structures varied and errors minimized?
        
        Format your response like this:
        **Overall Band Score: X.X**
        
        **Task Achievement (X/9):** [Feedback on data accuracy and overview]
        
        **Coherence and Cohesion (X/9):** [Feedback on organization]
        
        **Lexical Resource (X/9):** [Feedback on vocabulary]
        
        **Grammar (X/9):** [Feedback on sentence structures]
        
        **Main Tips:** [Actionable improvements in simple English]
        """
        
        # The chart, when there is one, so the report's data can be checked
        return self._generate(self._with_image(prompt, image_file))



    def generate_ielts_writing_task1_academic(self, topic, image_file=None):
        """
        Generate a Band 9 IELTS Academic Writing Task 1 Report.
        Supports optional image input for data interpretation.
        """
        prompt = f"""
        Act as an IELTS Band 9 Writing Expert. Write a high-scoring Band 9 Academic Task 1 Report.
        
        Topic/Instructions: {topic}
        
        If an image is provided, analyze the data accurately and describe the main features, trends, and comparisons.
        
        Structure:
        - Introduction (Paraphrase the question)
        - Overview (Summarize main trends/features clearly)
        - Body Paragraph 1 (Detail specific data)
        - Body Paragraph 2 (Detail specific data)
        
        Ensure:
        - Factual and objective tone
        - Accurate data reporting (if image provided) or plausible hypothetical data (if no image)
        - Wide range of vocabulary and complex sentence structures
        
        Return ONLY the report text.
        """
        
        return self._generate(self._with_image(prompt, image_file))

    def generate_ielts_writing_task1_general(self, topic):
        """
        Generate a Band 9 IELTS General Writing Task 1 Letter.
        """
        prompt = f"""
        Act as an IELTS Band 9 Writing Expert. Write a high-scoring Band 9 General Training Task 1 Letter.
        
        Topic/Scenario: {topic}
        
        Structure:
        - Salutation (Dear Sir/Madam, Dear John, etc. based on tone)
        - Opening Statement (Purpose of writing)
        - Bullet Point 1 Coverage
        - Bullet Point 2 Coverage
        - Bullet Point 3 Coverage
        - Closing Statement
        - Sign-off
        
        Ensure:
        - Appropriate tone (Formal, Semi-formal, or Informal)
        - Clear purpose
        - Natural vocabulary and grammar
        
        Return ONLY the letter text.
        """
        
        return self._generate(prompt)

    def check_ielts_writing_task1_general(self, question, answer):
        """
        Use Gemini to check IELTS General Writing Task 1 answer (Letter)
        """
        standard_info = """
        IELTS General Training Writing Task 1 Requirements:
        - Time: Suggested 20 minutes
        - Length: Minimum 150 words
        - Content: Write a letter based on an everyday scenario (complaining, requesting, apologizing, etc.).
        - Tone: Must be consistent (Formal, Semi-formal, or Informal) based on the recipient.
        - Structure: Must include suitable salutation, opening statement of purpose, three paragraphs covering the bullet points, and a polite closing.
        - Scoring focus: Task Achievement (covering all 3 bullet points), Coherence and Cohesion, Lexical Resource, Grammatical Range and Accuracy.
        """

        prompt = f"""
        {standard_info}
        
        Evaluate this IELTS General Training Writing Task 1 Letter based on the provided Scenario/Topic and the student's Answer.
        
        Scenario: {question}
        
        Answer: {answer}
        
        Evaluate each area (0-9):
        1. Task Achievement: Did they cover all three bullet points? Is the tone appropriate and consistent? Is the purpose clear?
        2. Coherence and Cohesion: Is the letter well-organized? Are transition words used naturally?
        3. Lexical Resource: Is the vocabulary varied and suitable for the tone?
        4. Grammatical Range and Accuracy: Are structures varied and errors minimized?
        
        Format your response like this in simple English:
        **Overall Band Score: X.X**
        
        **Task Achievement (X/9):** [Feedback on tone, purpose, and bullet points]
        
        **Coherence and Cohesion (X/9):** [Feedback on organization and flow]
        
        **Lexical Resource (X/9):** [Feedback on vocabulary use]
        
        **Grammar (X/9):** [Feedback on sentence structures and accuracy]
        
        **Main Tips:** [Actionable improvements for this letter]
        """
        
        return self._generate(prompt)


    def check_spelling_grammar(self, answer):
        """
        Use Gemini to identify spelling and grammar errors
        """
        prompt = f"""
        Analyze this text for spelling and grammar errors. Return ONLY a valid JSON array.
        
        Text: {answer}
        
        For each error found, create a JSON object with these fields:
        - "error": the misspelled or incorrect word/phrase
        - "correction": the correct spelling or form
        - "type": either "spelling" or "grammar"
        - "pos": part of speech (noun, verb, adjective, adverb, pronoun, preposition, etc.)
        - "example": a short example sentence using the correct form
        
        Return ONLY the JSON array, nothing else. Format:
        [
            {{"error": "recieve", "correction": "receive", "type": "spelling", "pos": "verb", "example": "I will receive the package tomorrow."}},
            {{"error": "thier", "correction": "their", "type": "spelling", "pos": "pronoun", "example": "They left their books on the table."}}
        ]
        
        If no errors found, return an empty array: []
        
        IMPORTANT: Return ONLY valid JSON, no explanations or markdown.
        """
        
        # Optional extra: if it fails, the band score is still shown, with no issue list
        try:
            errors = json.loads(_strip_fences(self._generate(prompt)))
            return errors if isinstance(errors, list) else []
        except (AIServiceError, ValueError) as e:
            log.warning('Spelling and grammar check failed: %s', e)
            return []

    def generate_ielts_speaking_sample(self, part, topic, ideas=""):
        """
        Generate a Band 9 sample answer for IELTS Speaking Part 1, 2, or 3
        """
        prompt = f"""
        Act as an IELTS Band 9 candidate. Generate a high-scoring sample answer for IELTS Speaking Part {part}.
        
        Topic/Question: {topic}
        Optional Ideas to include: {ideas}
        
        Requirements:
        - Part 1: Provide a concise, natural, and friendly answer (3-4 sentences).
        - Part 2: Provide a full 2-minute "long turn" response (approx 200-250 words) with clear structure.
        - Part 3: Provide a detailed, abstract, and well-justified response (approx 100-150 words).
        
        Use natural fillers (like "well", "actually", "to be honest") where appropriate to sound like a native speaker.
        Ensure complex grammatical structures and high-level vocabulary are used naturally.
        
        Return ONLY the sample answer text.
        """
        
        return self._generate(prompt)

    def evaluate_ielts_speaking(self, part, topic, transcript, audio_file=None):
        """
        Evaluate an IELTS Speaking answer based on a transcript and optional audio.

        audio_file is one uploaded file, or a list of (label, file) for several
        recorded answers, each labelled with its question.
        """
        prompt = f"""
        Act as an IELTS Speaking Examiner. Evaluate this IELTS Speaking Part {part} response.
        
        Topic: {topic}
        Transcript (for reference): {transcript}
        
        If audio is provided, listen carefully to assess pronunciation, intonation, and fluency
        (pace, pauses and hesitation). The audio is the answer itself: if it and the transcript
        differ, trust the audio. Several audio clips each follow a line naming their question.
        If there is no transcript, work from the audio alone.
        
        Provide scores (0-9) and detailed feedback for IELTS criteria.
        
        Format your response ONLY as a valid JSON object with these EXACT fields:
        {{
            "overall_band": 7.5,
            "fluency_score": 7.0,
            "lexical_score": 8.0,
            "grammar_score": 7.5,
            "pronunciation_score": 7.0,
            "fluency_feedback": "Short feedback on fluency...",
            "lexical_feedback": "Short feedback on vocabulary...",
            "grammar_feedback": "Short feedback on grammar...",
            "pronunciation_feedback": "Short feedback on pronunciation...",
            "repetitive_words": ["actually", "basically", "like"],
            "polished_transcript": "A band 9 version of the answer...",
            "main_tips": ["Tip 1", "Tip 2"]
        }}
        
        For "repetitive_words", identify 3-5 words or short phrases that the speaker overuses unnaturally (e.g., "like", "you know", "actually"). If none, return an empty list.
        
        Do not include any text before or after the JSON.

        """
        
        parts = [types.Part.from_text(text=prompt)]
        clips = audio_file if isinstance(audio_file, list) else ([(None, audio_file)] if audio_file else [])
        for label, clip in clips:
            clip.seek(0)
            if label:
                parts.append(types.Part.from_text(text=f'Audio clip, {label}'))
            # A recording's type can carry parameters ("audio/webm;codecs=opus"); the API wants the bare type.
            # Default to audio/webm if the type is missing.
            mime = (clip.content_type or 'audio/webm').split(';')[0].strip()
            parts.append(types.Part.from_bytes(data=clip.read(), mime_type=mime))

        text = self._generate(types.Content(role="user", parts=parts))
        try:
            evaluation = json.loads(_strip_fences(text))
        except ValueError as e:
            raise AIServiceError(f'Speaking reply is not JSON: {e}') from e
        if not isinstance(evaluation, dict):
            raise AIServiceError('Speaking reply is not a JSON object')
        return evaluation





# Singleton instance
gemini_service = GeminiService()
