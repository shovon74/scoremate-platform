from models import db
from utils import test_meta
from uuid import uuid4
from datetime import datetime


class SpeakingTest(db.Model):
    """A Speaking test from the bank: Part 1, Part 2 and Part 3 of one Cambridge test.

    The same test serves Academic and General Training, so there is no category.

    test_json = {"parts": [
        {"part": 1, "title": "Hairstyles", "encourage": 15, "aim": 30, "stop": 45, "prep": 0,
         "topics": [{"title": "Hairstyles", "questions": ["Where do you ...?", ...]}],
         "source_url": "..."},
        {"part": 2, "title": "A time when ...", "encourage": 60, "aim": 120, "stop": 135, "prep": 60,
         "cue_card": {"intro": "Describe ...", "points": ["where ...", ...], "closing": "and explain ..."},
         "source_url": "..."},
        {"part": 3, "title": "A & B", "encourage": 30, "aim": 60, "stop": 90, "prep": 0,
         "topics": [{"title": "A", "questions": [...]}, {"title": "B", "questions": [...]}],
         "source_url": "..."}
    ]}
    Times are seconds per answer: "stop" is the recording limit, "prep" the thinking time
    before the answer. Built by scripts/jumpinto_scraper/8_scrape_speaking.py and uploaded with
    scripts/upload_tests.py --module speaking. Scores are saved as EvaluationResult rows
    (module speaking_part1..3), like the "your own question" Speaking pages, with
    EvaluationResult.test_slug set to this test's slug.
    """
    __tablename__ = 'speaking_test'

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    title        = db.Column(db.String(200), nullable=False)
    slug         = db.Column(db.String(200), unique=True, nullable=False)
    source_book  = db.Column(db.String(100))                      # "Cambridge IELTS 21"
    book         = db.Column(db.Integer)                          # 21
    test_number  = db.Column(db.Integer)                          # 1-4
    test_json    = db.Column(db.JSON, nullable=False)
    is_published = db.Column(db.Boolean, default=False)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    # Filter metadata, filled in on every save (utils/test_meta.py)
    provider       = db.Column(db.String(40))   # "cambridge" (utils/providers.py)
    question_types = db.Column(db.JSON)         # filter keys, utils/question_types.py

    def part(self, number):
        """The part dict for Part 1, 2 or 3, or None."""
        for p in (self.test_json or {}).get('parts', []):
            if p.get('part') == number:
                return p
        return None

    def summary(self):
        """Metadata and each part's topic, for lists."""
        def topic(n):
            p = self.part(n) or {}
            return p.get('title')
        return {
            'id':           self.id,
            'title':        self.title,
            'slug':         self.slug,
            'source_book':  self.source_book,
            'book':         self.book,
            'test_number':  self.test_number,
            'provider':     self.provider,
            'question_types': self.question_types or [],
            'is_published': self.is_published,
            'part1':        topic(1),
            'part2':        topic(2),
            'part3':        topic(3),
        }

    def __repr__(self):
        return f'<SpeakingTest {self.slug}>'


test_meta.attach(SpeakingTest, 'speaking')
