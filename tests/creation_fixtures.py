"""Evidence fixtures for tests of stages after research."""
from studio import creation_research as research


def coverage(ref='REF-001', text='A documented fact.'):
    return {'questions': [{'question': 'What does the evidence show?', 'claims': ['CLAIM-001']}],
            'claims': [{'id': 'CLAIM-001', 'text': text, 'status': 'confirmed',
                        'evidence': [{'reference': ref, 'origin': 'Original research', 'primary': True}],
                        'reason': 'Direct primary evidence in the test fixture.'}], 'queries': []}


def bind_review(project):
    report = coverage(project['sources'][0]['id'])
    project['research_review'] = research.validate_review(project, report)
    project['research_review_fingerprint'] = research.fingerprint(project)
    project['research_review_document_fingerprint'] = project['research_review_fingerprint']
    project['research_review_document'] = project['documents']['01_pesquisa_referencias.md']['sha256']
