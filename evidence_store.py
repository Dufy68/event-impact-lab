"""Eligible document search and per-role passage-access provenance."""
import datetime as dt
import json
from pathlib import Path
import re
import threading

from evidence import normalized

ROOT = Path(__file__).resolve().parent

def load(name):
    return json.loads((ROOT / 'data' / name).read_text())

def parse_time(value):
    result = dt.datetime.fromisoformat(value.replace('Z', '+00:00'))
    if result.tzinfo is None:
        raise ValueError('Assessment time must include a time zone.')
    return result.astimezone(dt.timezone.utc)

def eligible(doc, cutoff):
    try:
        if doc.get('published_at'):
            return parse_time(doc['published_at']) <= parse_time(cutoff)
        # Date-only sources: wait until the full publication day has ended in UTC.
        # This is conservative and deliberately excludes same-day intraday use.
        end = dt.datetime.combine(dt.date.fromisoformat(doc['published_date']) + dt.timedelta(days=1), dt.time(), dt.timezone.utc)
        return end <= parse_time(cutoff)
    except (ValueError, KeyError, TypeError):
        return False

def words(text):
    return set(re.findall(r'[a-z0-9]+', text.lower()))


class EvidenceStore:
    """A handed-off quotation permits quoting that passage, not its whole PDF."""

    def __init__(self, documents, ticker, cutoff):
        self.allowed = {
            doc['id']: doc for doc in documents
            if doc.get('ticker', '').upper() in (ticker.upper(), '*') and eligible(doc, cutoff)
        }
        self.seen = set()  # Run-wide diagnostics only; agent validation uses access_route.
        self.reads = {}
        self.received = {}
        self.lock = threading.Lock()

    def search(self, query):
        terms = words(str(query))
        ranked = sorted(self.allowed.values(), key=lambda doc: (
            -len(terms & words(doc['text'] + ' ' + doc['title'])), doc['id']))
        return [dict(id=doc['id'], title=doc['title'], kind=doc['kind'],
                     published_date=doc.get('published_date'), section=doc.get('section'),
                     preview=doc['text'][:180]) for doc in ranked[:5]
                if terms & words(doc['text'] + ' ' + doc['title'])]

    def read(self, role, document_id):
        doc = self.allowed.get(document_id) if isinstance(document_id, str) else None
        if not doc:
            return {'error': 'Document unavailable or outside assessment cutoff.'}
        with self.lock:
            self.seen.add(document_id)
            self.reads.setdefault(role, set()).add(document_id)
        return dict(doc)

    def receive(self, recipient, sender, claims):
        """Only the harness calls this with already checked factual claims."""
        with self.lock:
            entries = self.received.setdefault(recipient, [])
            for claim in claims:
                for ref in claim['evidence_refs']:
                    item = {'from_role': sender, 'claim_id': claim['claim_id'],
                            'evidence_id': ref['evidence_id'], 'quote': ref['quote']}
                    if item not in entries:
                        entries.append(item)

    def access_route(self, role, document_id, quote):
        with self.lock:
            if role is None:
                # Compatibility for manual validation; never used by live workflows.
                return 'run_wide_manual_check' if document_id in self.seen else None
            if document_id in self.reads.get(role, set()):
                return 'direct_read'
            for item in self.received.get(role, []):
                if item['evidence_id'] == document_id and normalized(quote) in normalized(item['quote']):
                    return 'handoff_from:' + item['from_role']
        return None

    def snapshot(self):
        with self.lock:
            roles = sorted(set(self.reads) | set(self.received))
            return {role: {'direct_reads': sorted(self.reads.get(role, set())),
                           'received_passages': list(self.received.get(role, []))}
                    for role in roles}
