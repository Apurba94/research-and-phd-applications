"""Declarative data model. The database tables, validation and the generic GUI forms all derive from this."""


class Field:
    def __init__(self, name, label, kind="text", choices=None, required=False, ref=None, width=None, list_col=False,
                 default=None):
        self.name, self.label, self.kind, self.choices = name, label, kind, choices
        self.required, self.ref, self.width, self.list_col, self.default = required, ref, width, list_col, default


class Entity:
    def __init__(self, name, label, plural, title_field, fields, order=None):
        self.name, self.label, self.plural, self.title_field = name, label, plural, title_field
        self.fields, self.order = fields, order or "id"

    def field(self, name):
        return next(f for f in self.fields if f.name == name)

    def list_fields(self):
        return [f for f in self.fields if f.list_col]


APP_STATUS = ["Researching", "Preparing", "Ready to submit", "Submitted", "Under review", "Interview", "Offer",
              "Accepted", "Rejected", "Withdrawn"]
ACTIVE_STATUS = APP_STATUS[:3]
CLOSED_STATUS = ["Accepted", "Rejected", "Withdrawn"]
PRIORITY = ["High", "Medium", "Low"]
CONTACT_STATUS = ["To contact", "Contacted", "Replied", "Positive", "Meeting scheduled", "Declined", "No reply"]
FUNDING_STATUS = ["Researching", "Preparing", "Applied", "Awarded", "Rejected"]
DOC_KINDS = ["Statement of Purpose", "Research Proposal", "CV", "Cover Letter", "Personal Statement",
             "Writing Sample", "Other"]
LETTER_STATUS = ["Not requested", "Requested", "Promised", "Submitted"]
READ_STATUS = ["To read", "Reading", "Read", "Cited"]
REF_TYPES = ["article", "book", "inproceedings", "incollection", "thesis", "report", "misc"]
MILESTONE_CAT = ["Coursework", "Literature", "Proposal", "Ethics", "Data", "Analysis", "Publication", "Teaching",
                 "Thesis", "Viva", "Other"]
LOG_KINDS = ["Reading", "Writing", "Experiment", "Analysis", "Meeting", "Coding", "Teaching", "Other"]


ENTITIES = {e.name: e for e in [
    Entity("program", "Application", "Applications", "programme", [
        Field("university", "University", required=True, list_col=True, width=24),
        Field("programme", "Programme", required=True, list_col=True, width=26),
        Field("degree", "Degree", "choice", ["PhD", "MPhil", "Masters by Research", "Research Assistant",
                                             "Postdoc", "Other"], default="PhD"),
        Field("department", "Department"),
        Field("country", "Country", list_col=True, width=12),
        Field("deadline", "Deadline", "date", list_col=True, width=11),
        Field("status", "Status", "choice", APP_STATUS, default="Researching", list_col=True, width=14),
        Field("priority", "Priority", "choice", PRIORITY, default="Medium", list_col=True, width=8),
        Field("fit", "Fit (1-5)", "int", default=3),
        Field("funded", "Funding guaranteed", "bool"),
        Field("fee", "Application fee", "number"),
        Field("currency", "Currency", default="USD"),
        Field("portal", "Portal URL"),
        Field("url", "Programme URL"),
        Field("submitted_on", "Submitted on", "date"),
        Field("decision_on", "Decision on", "date"),
        Field("notes", "Notes", "long"),
    ], "COALESCE(deadline, '9999'), id"),
    Entity("requirement", "Requirement", "Checklist items", "title", [
        Field("program_id", "Application", "ref", ref="program", required=True, list_col=True, width=26),
        Field("title", "Item", required=True, list_col=True, width=32),
        Field("due", "Due", "date", list_col=True, width=11),
        Field("done", "Done", "bool", list_col=True, width=6),
    ], "done, COALESCE(due, '9999'), id"),
    Entity("supervisor", "Supervisor", "Supervisors", "name", [
        Field("name", "Name", required=True, list_col=True, width=22),
        Field("title", "Title", default="Prof."),
        Field("university", "University", list_col=True, width=22),
        Field("department", "Department"),
        Field("email", "Email", list_col=True, width=24),
        Field("url", "Web page"),
        Field("status", "Status", "choice", CONTACT_STATUS, default="To contact", list_col=True, width=14),
        Field("last_contact", "Last contact", "date", list_col=True, width=11),
        Field("next_followup", "Next follow-up", "date", list_col=True, width=11),
        Field("program_id", "Application", "ref", ref="program"),
        Field("interests", "Research interests", "long"),
        Field("notes", "Notes", "long"),
    ], "name"),
    Entity("message", "Message", "Correspondence", "subject", [
        Field("supervisor_id", "Supervisor", "ref", ref="supervisor", required=True, list_col=True, width=22),
        Field("day", "Date", "date", required=True, list_col=True, width=11),
        Field("direction", "Direction", "choice", ["Sent", "Received"], default="Sent", list_col=True, width=9),
        Field("subject", "Subject", list_col=True, width=36),
        Field("body", "Text", "long"),
    ], "day DESC, id DESC"),
    Entity("funding", "Funding source", "Funding", "name", [
        Field("name", "Name", required=True, list_col=True, width=30),
        Field("provider", "Provider", list_col=True, width=20),
        Field("country", "Country"),
        Field("amount", "Amount per year", "number", list_col=True, width=11),
        Field("currency", "Currency", default="USD"),
        Field("years", "Years", "int"),
        Field("deadline", "Deadline", "date", list_col=True, width=11),
        Field("status", "Status", "choice", FUNDING_STATUS, default="Researching", list_col=True, width=12),
        Field("program_id", "Application", "ref", ref="program"),
        Field("url", "URL"),
        Field("eligibility", "Eligibility", "long"),
        Field("notes", "Notes", "long"),
    ], "COALESCE(deadline, '9999'), id"),
    Entity("referee", "Referee", "Referees", "name", [
        Field("name", "Name", required=True, list_col=True, width=24),
        Field("title", "Title", default="Prof."),
        Field("institution", "Institution", list_col=True, width=26),
        Field("email", "Email", list_col=True, width=26),
        Field("relationship", "Relationship", list_col=True, width=20),
        Field("notes", "Notes", "long"),
    ], "name"),
    Entity("letter", "Reference letter", "Reference letters", "status", [
        Field("referee_id", "Referee", "ref", ref="referee", required=True, list_col=True, width=22),
        Field("program_id", "Application", "ref", ref="program", required=True, list_col=True, width=28),
        Field("status", "Status", "choice", LETTER_STATUS, default="Not requested", list_col=True, width=13),
        Field("requested_on", "Requested on", "date", list_col=True, width=11),
        Field("due", "Due", "date", list_col=True, width=11),
    ], "COALESCE(due, '9999'), id"),
    Entity("test", "Test score", "Test scores", "name", [
        Field("name", "Test", "choice", ["IELTS", "TOEFL iBT", "PTE", "Duolingo", "GRE", "GMAT", "Other"],
              required=True, list_col=True, width=12),
        Field("score", "Score", list_col=True, width=14),
        Field("taken", "Taken", "date", list_col=True, width=11),
        Field("expires", "Expires", "date", list_col=True, width=11),
        Field("notes", "Notes", "long"),
    ], "COALESCE(expires, '9999')"),
    Entity("document", "Document", "Documents", "title", [
        Field("title", "Title", required=True, list_col=True, width=34),
        Field("kind", "Kind", "choice", DOC_KINDS, default="Statement of Purpose", list_col=True, width=20),
        Field("program_id", "Application", "ref", ref="program", list_col=True, width=26),
        Field("word_limit", "Word limit", "int", list_col=True, width=9),
        Field("body", "Text", "long"),
        Field("updated", "Updated", "date", list_col=True, width=11),
    ], "updated DESC, id DESC"),
    Entity("reference", "Reference", "Library", "title", [
        Field("citekey", "Key", list_col=True, width=16),
        Field("rtype", "Type", "choice", REF_TYPES, default="article"),
        Field("title", "Title", required=True, list_col=True, width=44),
        Field("authors", "Authors (; separated)", list_col=True, width=26),
        Field("year", "Year", "int", list_col=True, width=6),
        Field("venue", "Journal / venue", list_col=True, width=22),
        Field("volume", "Volume"),
        Field("issue", "Issue"),
        Field("pages", "Pages"),
        Field("publisher", "Publisher"),
        Field("doi", "DOI"),
        Field("url", "URL"),
        Field("tags", "Tags (comma separated)"),
        Field("status", "Status", "choice", READ_STATUS, default="To read", list_col=True, width=8),
        Field("rating", "Rating (1-5)", "int"),
        Field("abstract", "Abstract", "long"),
        Field("notes", "Notes", "long"),
    ], "year DESC, id DESC"),
    Entity("milestone", "Milestone", "PhD timeline", "title", [
        Field("title", "Milestone", required=True, list_col=True, width=36),
        Field("category", "Category", "choice", MILESTONE_CAT, default="Other", list_col=True, width=12),
        Field("start", "Start", "date", required=True, list_col=True, width=11),
        Field("end", "End", "date", required=True, list_col=True, width=11),
        Field("progress", "Progress %", "int", default=0, list_col=True, width=9),
        Field("notes", "Notes", "long"),
    ], "start, end"),
    Entity("task", "Task", "Tasks", "title", [
        Field("title", "Task", required=True, list_col=True, width=40),
        Field("due", "Due", "date", list_col=True, width=11),
        Field("priority", "Priority", "choice", PRIORITY, default="Medium", list_col=True, width=8),
        Field("program_id", "Application", "ref", ref="program", list_col=True, width=26),
        Field("done", "Done", "bool", list_col=True, width=6),
        Field("notes", "Notes", "long"),
    ], "done, COALESCE(due, '9999'), id"),
    Entity("log", "Log entry", "Research log", "notes", [
        Field("day", "Date", "date", required=True, list_col=True, width=11),
        Field("kind", "Activity", "choice", LOG_KINDS, default="Reading", list_col=True, width=12),
        Field("minutes", "Minutes", "int", list_col=True, width=8),
        Field("notes", "Notes", "long", list_col=True, width=50),
    ], "day DESC, id DESC"),
    Entity("cost", "Cost", "Costs", "label", [
        Field("label", "Item", required=True, list_col=True, width=30),
        Field("program_id", "Application", "ref", ref="program", list_col=True, width=26),
        Field("amount", "Amount", "number", required=True, list_col=True, width=10),
        Field("currency", "Currency", default="USD", list_col=True, width=8),
        Field("paid", "Paid", "bool", list_col=True, width=6),
    ], "id"),
]}

PROFILE_FIELDS = [("full_name", "Full name"), ("email", "Email"), ("degree", "Current degree"),
                  ("institution", "Current institution"), ("gpa", "GPA / class"),
                  ("field", "Field of study"), ("topic", "Proposed research topic"),
                  ("interests", "Research interests"), ("base_currency", "Base currency")]
