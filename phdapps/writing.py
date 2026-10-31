"""Templates with merge fields: emails to supervisors and referees, and skeletons for key documents."""
import re

EMAILS = {
    "First email to a supervisor": (
        "Prospective PhD student: {{topic}}",
        """Dear {{title}} {{surname}},

I am {{full_name}}, {{degree}} graduate of {{institution}}, and I am preparing a PhD application to {{university}} for {{year}} entry.

I am writing because of your work on {{interests}}. [Name one specific paper of theirs and what you took from it.]

My proposed project asks: [one-sentence research question]. It connects to your work because [specific link]. I have attached a two-page proposal and my CV.

Would you be open to supervising this project, or to a short call about whether it fits your group? I can adapt the topic to your current priorities.

Kind regards,
{{full_name}}
{{email}}"""),
    "Follow-up to a supervisor": (
        "Re: Prospective PhD student: {{topic}}",
        """Dear {{title}} {{surname}},

I wrote to you on {{last_contact}} about a possible PhD project on {{topic}}. I appreciate how busy you are, so I am sending a short reminder in case my message was missed.

If you are not taking students this year, a brief note would help me plan, and any suggestion of a colleague to approach would be very welcome.

Kind regards,
{{full_name}}"""),
    "Thank you after a meeting": (
        "Thank you for our conversation",
        """Dear {{title}} {{surname}},

Thank you for your time today. The discussion of [specific point] was very useful, and I will rework the proposal around it.

As we agreed, I will send you [next step] by [date].

Kind regards,
{{full_name}}"""),
    "Request a reference letter": (
        "Request for a reference letter: PhD applications",
        """Dear {{title}} {{surname}},

I am applying for PhD positions, including {{programme}} at {{university}}, with a deadline of {{deadline}}. Would you be willing to write a reference letter for me?

To make this easier, I have attached my CV, draft statement and a list of deadlines. It would help if the letter could speak to [specific project or skill you know first-hand].

If you can do this, the university will send you the link directly. If it is not possible, I completely understand.

Thank you,
{{full_name}}"""),
    "Remind a referee": (
        "Reminder: reference letter for {{university}} due {{deadline}}",
        """Dear {{title}} {{surname}},

Thank you again for agreeing to support my application. The letter for {{programme}} at {{university}} is due on {{deadline}}, so I wanted to send a gentle reminder. The link should be in your inbox; please tell me if you need it sent again.

Kind regards,
{{full_name}}"""),
    "Accept an offer": (
        "Acceptance of offer: {{programme}}",
        """Dear {{title}} {{surname}},

I am delighted to accept your offer of a place on {{programme}} at {{university}}. Please let me know the next steps.

Kind regards,
{{full_name}}"""),
    "Decline an offer": (
        "Offer for {{programme}}",
        """Dear {{title}} {{surname}},

Thank you for the offer of a place on {{programme}}. After careful thought, I have decided to accept a place elsewhere. I am grateful for the time you gave my application and hope we can stay in touch.

Kind regards,
{{full_name}}"""),
}

DOCUMENTS = {
    "Statement of Purpose": """[Opening: the specific research problem that drives you, not your life story.]

Research background
[The most relevant project: your question, method, result and what you personally did.]

What I learned
[How that work shaped the question you want to pursue next.]

Proposed direction
[The research you want to do, and why it matters now.]

Why this programme
[Named supervisors, groups, facilities or data at {{university}}, and exactly how they fit.]

Career goal
[Where this PhD takes you.]
""",
    "Research Proposal": """Title
{{topic}}

Background and literature
[What is known, with citations, and the gap you have found.]

Research question and aims
[One main question, two to four objectives.]

Methodology
[Design, data or participants, instruments, analysis, and why this method suits the question.]

Ethics
[Approvals needed and how you will handle risks.]

Timeline
[Year-by-year plan with milestones.]

Significance
[Contribution to knowledge and practice.]

References
""",
    "CV": """{{full_name}}
{{email}}

Education
[Degree, institution, dates, GPA, thesis title]

Research experience
[Role, group, dates, what you did and the result]

Publications and presentations

Skills
[Methods, software, languages]

Awards and funding

Referees
""",
    "Cover Letter": """Dear {{title}} {{surname}},

I am applying for the {{programme}} position at {{university}}. [Why this role.]

[Your most relevant experience and skills, with evidence.]

[What you would contribute to the group.]

Kind regards,
{{full_name}}
""",
}


def surname(name):
    parts = (name or "").replace(",", " ").split()
    return parts[-1] if parts else ""


def context(store, supervisor_id=None, program_id=None, referee_id=None):
    """Merge fields from the profile and the chosen supervisor, referee and application."""
    ctx = {k: v for k, v in store.profile().items() if v}
    person = None
    if supervisor_id:
        person = store.get("supervisor", supervisor_id)
        ctx.update({"last_contact": person.get("last_contact") or "", "interests": person.get("interests") or ""})
        if not program_id:
            program_id = person.get("program_id")
        ctx.setdefault("university", person.get("university") or "")
        if person.get("university"):
            ctx["university"] = person["university"]
    if referee_id:
        person = store.get("referee", referee_id)
    if person:
        ctx.update({"name": person["name"], "surname": surname(person["name"]), "title": person.get("title") or ""})
    if program_id:
        p = store.get("program", program_id)
        ctx.update({"university": p["university"], "programme": p["programme"], "deadline": p["deadline"] or "",
                    "department": p["department"] or "", "country": p["country"] or ""})
    return ctx


def merge(text, ctx):
    """Fill {{fields}}; unknown or empty fields stay visible so they are caught before sending."""
    return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: str(ctx.get(m.group(1)) or m.group(0)), text)


def unfilled(text):
    return sorted(set(re.findall(r"\{\{\s*\w+\s*\}\}|\[[^\]\n]{3,}\]", text)))
