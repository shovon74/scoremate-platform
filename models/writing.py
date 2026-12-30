from models import db
from utils import test_meta
from uuid import uuid4
from datetime import datetime


class WritingTest(db.Model):
    """A Writing test from the bank: Task 1 and Task 2 of one Cambridge test.

    test_json = {"tasks": [
        {"task": 1, "minutes": 20, "min_words": 150, "title": "...", "prompt": ["...", "..."],
         "image_url": "/static/images/writing/a21t1w1.jpg", "chart_type": "line_graph",
         "source_url": "..."},
        {"task": 2, "minutes": 40, "min_words": 250, "title": "...", "prompt": ["...", "..."],
         "image_url": null, "essay_type": "opinion", "source_url": "..."}
    ]}
    Built by scripts/jumpinto_scraper/7_scrape_writing.py and uploaded with
    scripts/upload_tests.py --module writing. Scores are saved as
    EvaluationResult rows, like the "your own question" Writing pages, with
    EvaluationResult.test_slug set to this test's slug.
    """
    __tablename__ = 'writing_test'

    id           = db.Column(db.String(36), primary_key=True, default=lambda: str(uuid4()))
    title        = db.Column(db.String(200), nullable=False)
    slug         = db.Column(db.String(200), unique=True, nullable=False)
    category     = db.Column(db.String(20), default='academic')  # "academic" | "general"
    source_book  = db.Column(db.String(100))                      # "Cambridge IELTS 21"
    book         = db.Column(db.Integer)                          # 21
    test_number  = db.Column(db.Integer)                          # 1-4
    test_json    = db.Column(db.JSON, nullable=False)
    is_published = db.Column(db.Boolean, default=False)
    created_at   = db.Column(db.DateTime, default=datetime.utcnow)

    # Filter metadata, filled in on every save (utils/test_meta.py)
    provider       = db.Column(db.String(40))   # "cambridge" (utils/providers.py)
    question_types = db.Column(db.JSON)         # filter keys, utils/question_types.py

    def task(self, number):
        """The task dict for Task 1 or Task 2, or None."""
        for t in (self.test_json or {}).get('tasks', []):
            if t.get('task') == number:
                return t
        return None

    def summary(self):
        """Metadata and a short look at each task, for lists."""
        def brief(n):
            t = self.task(n) or {}
            return {'title': t.get('title'), 'chart_type': t.get('chart_type'), 'letter_type': t.get('letter_type'),
                    'essay_type': t.get('essay_type')}
        return {
            'id':           self.id,
            'title':        self.title,
            'slug':         self.slug,
            'category':     self.category,
            'source_book':  self.source_book,
            'book':         self.book,
            'test_number':  self.test_number,
            'provider':     self.provider,
            'question_types': self.question_types or [],
            'is_published': self.is_published,
            'task1':        brief(1),
            'task2':        brief(2),
        }

    def __repr__(self):
        return f'<WritingTest {self.slug}>'


test_meta.attach(WritingTest, 'writing')
