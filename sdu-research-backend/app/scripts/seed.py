"""Run explicitly: python -m app.scripts.seed. All profiles are fictional."""

from sqlalchemy import select
from app.db.session import SessionLocal
from app.models import Researcher

DATA = [
    (
        "Dr. Aigerim Sadykova",
        "Computer Science",
        ["Natural Language Processing", "Education", "Healthcare"],
        "Multilingual sentiment analysis",
    ),
    (
        "Dr. Timur Beketov",
        "Health Sciences",
        ["Clinical Psychology", "Student Wellbeing", "Survey Design"],
        "Clinical assessment and survey design",
    ),
    (
        "Dr. Dana Omarova",
        "Data Science",
        ["Machine Learning", "Explainable AI", "Education"],
        "Interpretable predictive models",
    ),
    (
        "Dr. Aslan Nurpeisov",
        "Biotechnology",
        ["Biotechnology", "Genomics", "Healthcare"],
        "Laboratory experiments and genome analysis",
    ),
    (
        "Dr. Madina Serikova",
        "Computer Science",
        ["Cybersecurity", "Privacy", "Machine Learning"],
        "Privacy preserving learning",
    ),
    (
        "Dr. Arman Iskakov",
        "Physics",
        ["Astrophysics", "Satellite Imaging", "Climate"],
        "Image processing and astronomical observations",
    ),
]


# 20 topic pairs × 5 research approaches = 100 reproducible demo profiles.
TOPIC_PAIRS = [
    ("Natural Language Processing", "Healthcare", "clinical note classification", "Computer Science"),
    ("Psychology", "Education", "student wellbeing surveys", "Social Sciences"),
    ("Machine Learning", "Education", "explainable student outcome prediction", "Data Science"),
    ("Bioinformatics", "Biotechnology", "genome sequencing and biomarker discovery", "Life Sciences"),
    ("Cybersecurity", "Privacy", "privacy preserving intrusion detection", "Computer Science"),
    ("Remote Sensing", "Climate Science", "satellite observations of urban warming", "Earth Sciences"),
    ("Computer Vision", "Healthcare", "medical imaging and tumor detection", "Computer Science"),
    ("Statistics", "Healthcare", "causal inference in clinical trials", "Mathematics"),
    ("Renewable Energy", "Materials Science", "battery materials for solar energy storage", "Engineering"),
    ("Economics", "Sociology", "labor market migration and social inequality", "Social Sciences"),
    ("Finance", "Statistics", "credit risk estimation and portfolio optimization", "Business"),
    ("Robotics", "Computer Vision", "autonomous robot visual navigation", "Engineering"),
    ("Agriculture", "Water Resources", "crop irrigation and soil water management", "Environmental Sciences"),
    ("Astrophysics", "Statistics", "stellar observations and galaxy classification", "Physics"),
    ("Natural Language Processing", "Education", "multilingual language models for tutoring", "Computer Science"),
    ("Climate Science", "Water Resources", "hydrology and flood forecasting", "Earth Sciences"),
    ("Biotechnology", "Healthcare", "cell culture assays for disease diagnostics", "Life Sciences"),
    ("Privacy", "Healthcare", "federated learning for confidential patient records", "Computer Science"),
    ("Economics", "Renewable Energy", "policy evaluation of wind energy investment", "Economics"),
    ("Machine Learning", "Agriculture", "predictive models for crop disease monitoring", "Data Science"),
]
FIRST_NAMES = ['Amina', 'Timur', 'Dana', 'Aslan', 'Madina', 'Arman', 'Dina', 'Dias', 'Aliya', 'Nurlan']
LAST_NAMES = ['Akhmetova', 'Beketov', 'Omarova', 'Nurpeisov', 'Serikova', 'Iskakov', 'Karimova', 'Suleimenov', 'Tulegenova', 'Rakhimov']
APPROACHES = ['experimental validation', 'systematic evidence synthesis', 'longitudinal analysis', 'robust evaluation', 'applied field study']


def main():
    from app.services.academic import refresh_nlp
    with SessionLocal() as db:
        for i in range(100):
            primary, secondary, focus, department = TOPIC_PAIRS[i // 5]
            approach = APPROACHES[i % 5]
            key = f'demo-v1-{i:03d}'
            name = DATA[i][0] if i < len(DATA) else f'Dr. {FIRST_NAMES[i // 10]} {LAST_NAMES[i % 10]}'
            existing = db.scalar(select(Researcher).where(Researcher.demo_key == key))
            if existing is not None:
                continue
            # Upgrade the original six seed rows without changing their IDs.
            row = db.scalar(select(Researcher).where(Researcher.name == name, Researcher.user_id.is_(None), Researcher.demo_key.is_(None))) if i < len(DATA) else None
            if row is None:
                row = Researcher(name=name)
                db.add(row)
            if i < len(DATA):
                _, department, areas, focus = DATA[i]
                primary = areas[0]
                secondary = areas[-1]
            row.demo_key, row.is_demo = key, True
            row.department = department
            row.areas = [primary, secondary]
            row.expertise = f'{focus.capitalize()}; {approach}'
            row.bio = f'Fictional researcher for demonstration. Research focus: {focus}, combining {primary.lower()} and {secondary.lower()}. Experience in {approach}.'
            row.publications = [
                {'title': f'{focus.capitalize()}: {approach}', 'abstract': f'This synthetic study investigates {focus}. We combine {primary.lower()} with {secondary.lower()} through {approach}. Evaluation examines reproducibility, uncertainty, and practical limitations.', 'year': '2025', 'source': 'Demo (synthetic)', 'journal': 'Demonstration collection', 'provenance': []},
                {'title': f'{primary} methods for {secondary.lower()}', 'abstract': f'A synthetic publication on {primary.lower()} methods applied to {secondary.lower()}. The project addresses {focus} using comparative experiments and error analysis.', 'year': '2024', 'source': 'Demo (synthetic)', 'journal': 'Demonstration collection', 'provenance': []},
                {'title': f'Evaluating {focus} across settings', 'abstract': f'Synthetic benchmark of {focus} with emphasis on {approach}. Applications in {secondary.lower()} motivate collaboration with domain specialists.', 'year': '2023', 'source': 'Demo (synthetic)', 'journal': 'Demonstration collection', 'provenance': []},
            ]
            refresh_nlp(row)
        db.commit()
    print('Ready: 100 fictional demo researchers and 300 synthetic publications. Existing user records preserved.')


if __name__ == '__main__':
    main()
