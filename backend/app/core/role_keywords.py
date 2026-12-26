"""Default word lists for the cheap role pre-filter that runs before any model call."""

DEFAULT_TITLE_KEYWORDS = [
    "software", "developer", "engineer", "programmer", "ai", "ml", "machine learning", "data",
    "cloud", "devops", "sre", "it support", "ict", "help desk", "helpdesk", "service desk",
    "desktop support", "technical support", "systems administrator", "sysadmin", "network",
    "qa", "quality assurance", "tester", "game", "games", "frontend", "front end", "backend",
    "back end", "full stack", "fullstack", "web", "python", "java", "javascript", "typescript",
]  # fmt: skip

DEFAULT_REJECT_KEYWORDS = [
    "hospitality", "chef", "cook", "kitchen", "waiter", "waitress", "barista", "bartender",
    "retail", "cashier", "store", "sales", "telemarketer", "customer service", "driver",
    "delivery", "forklift", "warehouse", "cleaner", "cleaning", "nurse", "nursing", "aged care",
    "carer", "electrician", "plumber", "carpenter", "builder", "mechanic", "labourer",
    "mechanical engineer", "civil engineer", "electrical engineer", "structural engineer",
    "chemical engineer", "data entry", "fifo", "accountant", "bookkeeper", "receptionist",
    "development officer", "participation", "coach",
]  # fmt: skip

DEFAULT_HOME_PLACES = ["sydney", "nsw", "new south wales"]

DEFAULT_OTHER_PLACES = [
    "melbourne", "vic", "victoria", "brisbane", "qld", "queensland", "perth", "wa", "adelaide",
    "sa", "canberra", "act", "hobart", "tas", "tasmania", "darwin", "nt", "gold coast",
    "newcastle", "wollongong", "new zealand", "auckland", "wellington", "singapore", "london",
    "india", "philippines", "manila", "usa", "uk",
]  # fmt: skip
