from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from textwrap import shorten
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw, ImageFont
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Image as PdfImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "final-submission"
ASSETS = OUT / "assets"
OUT.mkdir(parents=True, exist_ok=True)
ASSETS.mkdir(parents=True, exist_ok=True)

PROJECT_NAME = "SPECS - PC Build Optimization System"
TEAM_MEMBERS = "Evan Nguyen and Hong An Tran"
COURSE = "CS 4800"
INSTRUCTOR = "Prof. Zaidi"
SEMESTER = "Fall 2026"
SUBMISSION_DEADLINE = "December 11, 2026"
EVIDENCE_DATE = "December 9, 2026"
DOCUMENT_VERSION = "Final submission v1.0"


def font(size: int, bold: bool = False):
    candidates = [
        Path("C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/calibrib.ttf" if bold else "C:/Windows/Fonts/calibri.ttf"),
    ]
    for candidate in candidates:
        if candidate.exists():
            return ImageFont.truetype(str(candidate), size)
    return ImageFont.load_default()


def wrap_lines(draw, text, fnt, width):
    words = text.split()
    lines, current = [], ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=fnt) <= width:
            current = trial
        else:
            if current:
                lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def diagram(name, title, nodes, edges, note=None):
    width, height = 1500, max(700, 240 + len(nodes) * 110)
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    title_font = font(34, True)
    label_font = font(22, True)
    body_font = font(18)
    draw.text((45, 28), title, fill="#17202a", font=title_font)
    positions = {}
    cols = 3 if len(nodes) > 6 else 2
    box_w, box_h = 360, 120
    x_gap, y_gap = 85, 75
    for index, (key, label, body, color) in enumerate(nodes):
        row, col = divmod(index, cols)
        x = 65 + col * (box_w + x_gap)
        y = 115 + row * (box_h + y_gap)
        positions[key] = (x, y, x + box_w, y + box_h)
        draw.rounded_rectangle((x, y, x + box_w, y + box_h), radius=18, fill=color, outline="#273746", width=3)
        lines = wrap_lines(draw, label, label_font, box_w - 32)
        ty = y + 14
        for line in lines[:2]:
            draw.text((x + 16, ty), line, fill="#17202a", font=label_font)
            ty += 28
        for line in wrap_lines(draw, body, body_font, box_w - 32)[:3]:
            draw.text((x + 16, ty + 4), line, fill="#273746", font=body_font)
            ty += 24
    for source, target, label in edges:
        sx0, sy0, sx1, sy1 = positions[source]
        tx0, ty0, tx1, ty1 = positions[target]
        sx, sy = (sx1, (sy0 + sy1) // 2) if sx1 < tx0 else (sx0, (sy0 + sy1) // 2)
        tx, ty = (tx0, (ty0 + ty1) // 2) if sx1 < tx0 else (tx1, (ty0 + ty1) // 2)
        draw.line((sx, sy, tx, ty), fill="#566573", width=4)
        arrow = [(tx, ty), (tx - 15 if tx > sx else tx + 15, ty - 9), (tx - 15 if tx > sx else tx + 15, ty + 9)]
        draw.polygon(arrow, fill="#566573")
        if label:
            draw.text(((sx + tx) // 2 - 50, (sy + ty) // 2 - 26), label, fill="#566573", font=body_font)
    if note:
        draw.text((50, height - 55), note, fill="#566573", font=body_font)
    path = ASSETS / f"{name}.png"
    img.save(path)
    return path


def draw_arrow(draw, start, end, color="#566573", width=3, dashed=False):
    """Draw a clean orthogonal-ish arrow with a small triangular head."""
    x1, y1 = start
    x2, y2 = end
    if dashed:
        if x1 == x2:
            for y in range(min(y1, y2), max(y1, y2), 16):
                draw.line((x1, y, x2, min(y + 8, max(y1, y2))), fill=color, width=2)
        else:
            for x in range(min(x1, x2), max(x1, x2), 16):
                draw.line((x, y1, min(x + 8, max(x1, x2)), y2), fill=color, width=2)
        return
    draw.line((x1, y1, x2, y2), fill=color, width=width)
    if abs(x2 - x1) >= abs(y2 - y1):
        direction = 1 if x2 >= x1 else -1
        head = [(x2, y2), (x2 - direction * 16, y2 - 9), (x2 - direction * 16, y2 + 9)]
    else:
        direction = 1 if y2 >= y1 else -1
        head = [(x2, y2), (x2 - 9, y2 - direction * 16), (x2 + 9, y2 - direction * 16)]
    draw.polygon(head, fill=color)


def uml_sequence(name, title, participants, messages, note=None):
    width, height = 1800, max(1040, 360 + len(messages) * 82 + 120)
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    title_font = font(34, True)
    header_font = font(20, True)
    body_font = font(18)
    small_font = font(16)
    draw.text((42, 26), title, fill="#17202a", font=title_font)
    margin, gap = 145, 70
    usable = width - (2 * margin)
    xs = {key: margin + int(i * usable / max(1, len(participants) - 1)) for i, (key, _label) in enumerate(participants)}
    header_y, header_h = 108, 76
    for key, label in participants:
        x = xs[key]
        box = (x - 115, header_y, x + 115, header_y + header_h)
        draw.rounded_rectangle(box, radius=12, fill="#eaf2f8", outline="#273746", width=3)
        lines = wrap_lines(draw, label, header_font, 205)
        for i, line in enumerate(lines[:2]):
            draw.text((x - draw.textlength(line, font=header_font) / 2, header_y + 14 + i * 25), line, fill="#17202a", font=header_font)
        draw.line((x, header_y + header_h, x, height - 130), fill="#7f8c8d", width=2)
        for y in range(header_y + header_h, height - 130, 18):
            draw.line((x, y, x, min(y + 9, height - 130)), fill="#7f8c8d", width=2)
    y = 260
    for source, target, label, kind in messages:
        sx, tx = xs[source], xs[target]
        active_color = "#1f618d" if kind == "call" else "#7b241c"
        draw_arrow(draw, (sx, y), (tx, y), color=active_color, width=3, dashed=kind == "return")
        text_w = draw.textlength(label, font=body_font)
        draw.text(((sx + tx) / 2 - text_w / 2, y - 30), label, fill="#17202a", font=body_font)
        y += 82
    if note:
        draw.text((48, height - 72), note, fill="#566573", font=small_font)
    path = ASSETS / f"{name}.png"
    img.save(path)
    return path


def structured_entity_diagram(name, title, boxes, relations, note=None):
    width, height = 1800, 1050
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    title_font = font(34, True)
    header_font = font(21, True)
    body_font = font(17)
    draw.text((42, 26), title, fill="#17202a", font=title_font)
    positions = {}
    for key, x, y, label, fields, fill in boxes:
        box_w = 300
        line_h = 28
        box_h = 64 + line_h * len(fields)
        positions[key] = (x, y, x + box_w, y + box_h)
    for source, target, label, cardinality in relations:
        sx0, sy0, sx1, sy1 = positions[source]
        tx0, ty0, tx1, ty1 = positions[target]
        vertical_down = sy1 <= ty0 and not (sx1 < tx0 or tx1 < sx0)
        vertical_up = ty1 <= sy0 and not (sx1 < tx0 or tx1 < sx0)
        if vertical_down:
            sx, sy = ((sx0 + sx1) // 2, sy1)
            tx, ty = ((tx0 + tx1) // 2, ty0)
            draw.line((sx, sy, tx, ty), fill="#566573", width=3)
            draw.line((tx, ty, tx - 10, ty + 18), fill="#566573", width=3)
            draw.line((tx, ty, tx + 10, ty + 18), fill="#566573", width=3)
        elif vertical_up:
            sx, sy = ((sx0 + sx1) // 2, sy0)
            tx, ty = ((tx0 + tx1) // 2, ty1)
            draw.line((sx, sy, tx, ty), fill="#566573", width=3)
            draw.line((tx, ty, tx - 10, ty - 18), fill="#566573", width=3)
            draw.line((tx, ty, tx + 10, ty - 18), fill="#566573", width=3)
        else:
            sx, sy = ((sx1, (sy0 + sy1) // 2) if sx1 <= tx0 else (sx0, (sy0 + sy1) // 2))
            tx, ty = ((tx0, (ty0 + ty1) // 2) if sx1 <= tx0 else (tx1, (ty0 + ty1) // 2))
            draw.line((sx, sy, tx, ty), fill="#566573", width=3)
            if sx1 <= tx0:
                draw.line((tx, ty, tx - 18, ty - 10), fill="#566573", width=3)
                draw.line((tx, ty, tx - 18, ty + 10), fill="#566573", width=3)
            else:
                draw.line((tx, ty, tx + 18, ty - 10), fill="#566573", width=3)
                draw.line((tx, ty, tx + 18, ty + 10), fill="#566573", width=3)
        draw.text(((sx + tx) // 2 - 40, (sy + ty) // 2 - 34), label, fill="#34495e", font=body_font)
        draw.text((sx + (18 if sx < tx else -52), sy + 12), cardinality[0], fill="#1f618d", font=body_font)
        draw.text((tx + (-52 if sx < tx else 18), ty + 12), cardinality[1], fill="#1f618d", font=body_font)
    for key, x, y, label, fields, fill in boxes:
        box_w = 300
        line_h = 28
        box_h = 64 + line_h * len(fields)
        draw.rectangle((x, y, x + box_w, y + box_h), fill=fill, outline="#273746", width=3)
        draw.rectangle((x, y, x + box_w, y + 58), fill="#d6eaf8", outline="#273746", width=3)
        draw.text((x + 14, y + 15), label, fill="#17202a", font=header_font)
        for index, field in enumerate(fields):
            draw.text((x + 14, y + 68 + index * line_h), field, fill="#273746", font=body_font)
    if note:
        draw.text((48, height - 70), note, fill="#566573", font=body_font)
    path = ASSETS / f"{name}.png"
    img.save(path)
    return path


def activity_diagram(name, title, steps, note=None):
    width, height = 1200, 1250
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    title_font = font(34, True)
    label_font = font(20, True)
    body_font = font(17)
    draw.text((42, 26), title, fill="#17202a", font=title_font)
    center = width // 2
    y = 115
    anchors = []
    for kind, label, body, color in steps:
        if kind == "decision":
            size = 125
            points = [(center, y), (center + size, y + size // 2), (center, y + size), (center - size, y + size // 2)]
            draw.polygon(points, fill=color, outline="#273746")
            tw = draw.textlength(label, font=label_font)
            draw.text((center - tw / 2, y + 40), label, fill="#17202a", font=label_font)
            anchors.append((center, y + size, kind, body))
            y += size + 110
        else:
            box_w, box_h = 620, 92
            x = center - box_w // 2
            draw.rounded_rectangle((x, y, x + box_w, y + box_h), radius=22, fill=color, outline="#273746", width=3)
            tw = draw.textlength(label, font=label_font)
            draw.text((center - tw / 2, y + 12), label, fill="#17202a", font=label_font)
            lines = wrap_lines(draw, body, body_font, box_w - 34)
            for i, line in enumerate(lines[:2]):
                tw = draw.textlength(line, font=body_font)
                draw.text((center - tw / 2, y + 43 + i * 20), line, fill="#273746", font=body_font)
            anchors.append((center, y + box_h, kind, body))
            y += box_h + 66
    for index in range(len(anchors) - 1):
        draw_arrow(draw, (anchors[index][0], anchors[index][1]), (anchors[index + 1][0], anchors[index + 1][1] - 8), color="#566573", width=3)
    if note:
        draw.text((48, height - 72), note, fill="#566573", font=body_font)
    path = ASSETS / f"{name}.png"
    img.save(path)
    return path


def use_case_diagram():
    name, title = "use-case-model", "SPECS use-case model"
    width, height = 1800, 1120
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)
    title_font = font(34, True)
    label_font = font(18, True)
    body_font = font(16)
    draw.text((42, 26), title, fill="#17202a", font=title_font)
    boundary = (470, 100, 1510, 1010)
    draw.rounded_rectangle(boundary, radius=12, outline="#273746", width=4)
    draw.text((500, 120), "SPECS application", fill="#17202a", font=label_font)
    actors = [(210, 275, "Builder"), (210, 650, "Authenticated\nuser"), (1630, 330, "Supabase\nAuth"), (1630, 700, "Gemini\nprovider"), (210, 940, "Developer")]
    for x, y, label in actors:
        draw.ellipse((x - 20, y, x + 20, y + 40), outline="#273746", width=3)
        draw.line((x, y + 40, x, y + 112), fill="#273746", width=3)
        draw.line((x - 32, y + 65, x + 32, y + 65), fill="#273746", width=3)
        draw.line((x, y + 112, x - 28, y + 155), fill="#273746", width=3)
        draw.line((x, y + 112, x + 28, y + 155), fill="#273746", width=3)
        for i, line in enumerate(label.split("\n")):
            tw = draw.textlength(line, font=body_font)
            draw.text((x - tw / 2, y + 168 + i * 20), line, fill="#17202a", font=body_font)
    cases = [
        (720, 220, "UC-01 Browse catalog"), (1110, 220, "UC-02 Generate recommendation"),
        (720, 390, "UC-03 Manual build and compatibility"), (1110, 390, "UC-04 Save and manage build"),
        (720, 560, "UC-05 Sign in and sign out"), (1110, 560, "UC-06 Use AI Advisor"),
        (720, 730, "UC-07 Import device build"), (1110, 730, "UC-08 Initialize local catalog"),
    ]
    case_pos = {}
    for x, y, label in cases:
        w, h = 300, 78
        draw.ellipse((x - w // 2, y, x + w // 2, y + h), fill="#eaf2f8", outline="#273746", width=3)
        lines = wrap_lines(draw, label, body_font, w - 24)
        for i, line in enumerate(lines[:2]):
            tw = draw.textlength(line, font=body_font)
            draw.text((x - tw / 2, y + 23 + i * 20), line, fill="#17202a", font=body_font)
        case_pos[label] = (x, y + h // 2)
    links = [("Builder", "UC-01 Browse catalog"), ("Builder", "UC-02 Generate recommendation"), ("Builder", "UC-03 Manual build and compatibility"), ("Authenticated\nuser", "UC-04 Save and manage build"), ("Builder", "UC-05 Sign in and sign out"), ("Builder", "UC-06 Use AI Advisor"), ("Builder", "UC-07 Import device build"), ("Developer", "UC-08 Initialize local catalog"), ("Supabase\nAuth", "UC-05 Sign in and sign out"), ("Gemini\nprovider", "UC-06 Use AI Advisor")]
    actor_pos = {label: (x, y + 75) for x, y, label in actors}
    for actor, case in links:
        draw.line((*actor_pos[actor], *case_pos[case]), fill="#7f8c8d", width=2)
    path = ASSETS / f"{name}.png"
    img.save(path)
    return path


def make_diagrams():
    diagrams = {}
    diagrams["context"] = diagram(
        "system-context",
        "SPECS system context",
        [
            ("user", "Builder", "Browses, configures, saves, compares", "#d6eaf8"),
            ("frontend", "React/Vite client", "Workflow UI and Supabase client", "#d5f5e3"),
            ("backend", "FastAPI API", "Versioned routes and auth boundary", "#fdebd0"),
            ("db", "Local PostgreSQL", "Components, users, builds, items", "#f5eef8"),
            ("supabase", "Supabase Auth", "JWT issuance and JWKS", "#e8f8f5"),
            ("gemini", "Gemini API", "Optional natural-language interpretation", "#f9ebea"),
            ("source", "TechFuelHQ source", "Catalog import input", "#fef9e7"),
        ],
        [("user", "frontend", "uses"), ("frontend", "backend", "/api/v1"), ("frontend", "supabase", "auth"), ("backend", "db", "SQLAlchemy"), ("backend", "supabase", "JWKS"), ("backend", "gemini", "Advisor"), ("backend", "source", "import")],
        "Implemented local topology; external services require configured credentials.",
    )
    diagrams["deployment"] = diagram(
        "deployment",
        "Verified local deployment",
        [
            ("browser", "Browser", "http://127.0.0.1:5173", "#d6eaf8"),
            ("vite", "Vite dev server", "React assets and /api proxy", "#d5f5e3"),
            ("uvicorn", "Uvicorn", "127.0.0.1:8000", "#fdebd0"),
            ("postgres", "PostgreSQL 18", "127.0.0.1:5432", "#f5eef8"),
            ("supabase", "Supabase project", "Hosted Auth/JWKS", "#e8f8f5"),
            ("gemini", "Gemini provider", "Advisor requests", "#f9ebea"),
        ],
        [("browser", "vite", "HTTP"), ("vite", "uvicorn", "/api"), ("uvicorn", "postgres", "SQL"), ("browser", "supabase", "Auth"), ("uvicorn", "supabase", "JWKS"), ("uvicorn", "gemini", "HTTPS")],
        "No production deployment or cloud infrastructure is claimed by this package.",
    )
    diagrams["logical"] = diagram(
        "logical-architecture",
        "Implemented logical architecture",
        [
            ("ui", "Presentation", "React components and app state", "#d6eaf8"),
            ("client", "API client", "Fetch, token provider, mapping", "#d5f5e3"),
            ("routes", "API routes", "health, components, compatibility, builds, advisor", "#fdebd0"),
            ("app", "Application services", "Recommendation and Gemini adapter", "#f9ebea"),
            ("domain", "Domain rules", "Compatibility and specifications", "#f5eef8"),
            ("repo", "Repositories", "Users, components, builds", "#e8f8f5"),
            ("db", "Persistence", "SQLAlchemy models/session/Alembic", "#fef9e7"),
        ],
        [("ui", "client", "calls"), ("client", "routes", "JSON"), ("routes", "app", "orchestrates"), ("app", "domain", "validates"), ("app", "repo", "loads/saves"), ("repo", "db", "queries")],
    )
    diagrams["components"] = diagram(
        "component-architecture",
        "Implemented component view",
        [
            ("frontend", "Frontend bundle", "AppShell, auth, API mappers", "#d6eaf8"),
            ("api", "FastAPI routers", "REST boundary and response models", "#fdebd0"),
            ("services", "Application services", "recommendation_tool, advisor", "#f9ebea"),
            ("domain", "Domain modules", "compatibility, specifications, recommendation", "#f5eef8"),
            ("models", "Models/repositories", "Component, User, Build, BuildItem", "#e8f8f5"),
            ("external", "External adapters", "Supabase JWKS, Gemini SDK, importer", "#d5f5e3"),
        ],
        [("frontend", "api", "HTTP"), ("api", "services", "use cases"), ("services", "domain", "rules"), ("services", "models", "data"), ("api", "external", "auth"), ("services", "external", "Gemini"), ("models", "external", "SQL")],
    )
    diagrams["class"] = structured_entity_diagram(
        "class-relationships",
        "UML class relationships",
        [
            ("settings", 100, 150, "Settings", ["database_url", "supabase_url", "gemini_model"], "#d6eaf8"),
            ("advisor", 750, 150, "GeminiAdvisorService", ["advise(prompt, session)", "_explain(...)"], "#f9ebea"),
            ("component", 1350, 150, "Component", ["id", "category", "specifications", "price"], "#e8f8f5"),
            ("user", 100, 500, "User", ["id", "supabase_subject", "email"], "#d5f5e3"),
            ("build", 750, 500, "Build", ["id", "owner_id", "name", "revision"], "#fdebd0"),
            ("item", 1350, 500, "BuildItem", ["build_id", "component_id", "quantity"], "#f5eef8"),
        ],
        [("settings", "advisor", "config", ("1", "1")), ("advisor", "component", "selects", ("1", "0..*")), ("user", "build", "owns", ("1", "0..*")), ("build", "item", "contains", ("1", "1..*")), ("component", "item", "selected by", ("1", "0..*"))],
        "Application classes and persistence entities shown from the implemented source model.",
    )
    diagrams["er"] = structured_entity_diagram(
        "er-diagram",
        "PostgreSQL entity relationship diagram",
        [
            ("users", 80, 220, "users", ["PK id", "supabase_subject", "email", "created_at"], "#d5f5e3"),
            ("builds", 500, 220, "builds", ["PK id", "FK owner_id", "name", "revision"], "#fdebd0"),
            ("items", 920, 220, "build_items", ["PK id", "FK build_id", "FK component_id", "quantity"], "#f5eef8"),
            ("components", 1340, 220, "components", ["PK id", "category", "specifications", "price provenance"], "#e8f8f5"),
            ("alembic", 500, 700, "alembic_version", ["PK version_num"], "#d6eaf8"),
        ],
        [("users", "builds", "owner_id", ("1", "N")), ("builds", "items", "build_id", ("1", "N")), ("components", "items", "component_id", ("1", "N"))],
        "Foreign keys and migration tracking reflect the verified local schema; row-level security is enabled by migration.",
    )
    diagrams["activity-build"] = activity_diagram(
        "activity-build-generation",
        "UML activity: generate and validate a build",
        [("start", "Start", "User submits budget, workload, storage, and preferences.", "#d6eaf8"), ("action", "Validate request", "FastAPI validates the recommendation request.", "#d5f5e3"), ("action", "Filter and score catalog", "Recommendation tool selects catalog candidates.", "#fdebd0"), ("action", "Run compatibility checks", "Deterministic engine validates the selected IDs.", "#f5eef8"), ("decision", "Compatible?", "yes -> build response; no -> safe infeasible response", "#fcf3cf"), ("end", "Return result", "Components, illustrative total, explanations, or safe error.", "#e8f8f5")],
        "The compatibility engine remains authoritative over generated selections.",
    )
    diagrams["activity-saved"] = activity_diagram(
        "activity-saved-build",
        "UML activity: authenticated save and refresh",
        [("start", "Start", "User has an active Supabase session.", "#d6eaf8"), ("action", "Attach bearer token", "Frontend sends the session token with the save request.", "#d5f5e3"), ("action", "Verify and persist", "FastAPI verifies JWT and commits owner-scoped build/items.", "#fdebd0"), ("decision", "Save accepted?", "yes -> reload list; no -> show safe error", "#fcf3cf"), ("action", "Refresh saved builds", "GET /builds returns only the authenticated owner’s records.", "#e8f8f5"), ("end", "End", "User can reopen, edit, compare, or delete the persisted build.", "#d5f5e3")],
        "Cross-user access remains a separately identified security verification item.",
    )
    diagrams["sequence-advisor"] = uml_sequence(
        "sequence-advisor",
        "UML sequence: Gemini Advisor request",
        [("browser", "Browser"), ("route", "FastAPI /advisor"), ("service", "GeminiAdvisorService"), ("gemini", "Gemini SDK"), ("tool", "Deterministic tool"), ("db", "PostgreSQL")],
        [("browser", "route", "POST prompt", "call"), ("route", "service", "advise(prompt)", "call"), ("service", "gemini", "function call: recommend_build", "call"), ("gemini", "service", "structured arguments", "return"), ("service", "tool", "recommend_build(args)", "call"), ("tool", "db", "load catalog", "call"), ("db", "tool", "components", "return"), ("tool", "service", "validated recommendation", "return"), ("service", "route", "AdvisorResponse", "return"), ("route", "browser", "HTTP 200 envelope", "return")],
        "Provider 503/504 failures are bounded by SDK retries; final failure returns status=unavailable without bypassing deterministic validation.",
    )
    diagrams["sequence-saved"] = uml_sequence(
        "sequence-saved-build",
        "UML sequence: authenticated saved-build persistence",
        [("browser", "Browser"), ("auth", "Supabase Auth"), ("route", "FastAPI route"), ("repo", "Build repository"), ("db", "PostgreSQL")],
        [("browser", "auth", "getSession()", "call"), ("auth", "browser", "access token", "return"), ("browser", "route", "POST /builds + Bearer", "call"), ("route", "auth", "verify JWT/JWKS", "call"), ("auth", "route", "subject valid", "return"), ("route", "repo", "upsert owner/build/items", "call"), ("repo", "db", "transaction commit", "call"), ("db", "repo", "saved rows", "return"), ("repo", "route", "BuildResponse", "return"), ("route", "browser", "201/200 JSON", "return"), ("browser", "route", "GET /builds after refresh", "call"), ("route", "repo", "owner-scoped query", "call"), ("repo", "browser", "saved build list", "return")],
        "The sequence documents the implemented owner-scoped persistence path; it does not claim live cross-user testing.",
    )
    diagrams["use-case"] = use_case_diagram()
    return diagrams


def set_cell_shading(cell, fill):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_text(cell, text, bold=False, color=None):
    cell.text = ""
    p = cell.paragraphs[0]
    run = p.add_run(str(text))
    run.bold = bold
    run.font.name = "Arial"
    run.font.size = Pt(9)
    if color:
        run.font.color.rgb = RGBColor.from_string(color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP


def add_word_table(doc, headers, rows):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.style = "Table Grid"
    for i, header in enumerate(headers):
        set_cell_text(table.rows[0].cells[i], header, True, "FFFFFF")
        set_cell_shading(table.rows[0].cells[i], "1F4E79")
    for row in rows:
        cells = table.add_row().cells
        for i, value in enumerate(row):
            set_cell_text(cells[i], value)
            if len(table.rows) % 2 == 0:
                set_cell_shading(cells[i], "F2F6FA")
    for row in table.rows:
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_after = Pt(2)
    doc.add_paragraph()
    return table


def setup_doc(title):
    doc = Document()
    section = doc.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.7)
    section.right_margin = Inches(0.7)
    styles = doc.styles
    styles["Normal"].font.name = "Arial"
    styles["Normal"].font.size = Pt(10)
    styles["Normal"].paragraph_format.space_after = Pt(5)
    for style_name, size, color in [("Title", 20, "1F4E79"), ("Heading 1", 15, "1F4E79"), ("Heading 2", 12, "2F5597"), ("Heading 3", 10, "2F5597")]:
        styles[style_name].font.name = "Arial"
        styles[style_name].font.size = Pt(size)
        styles[style_name].font.color.rgb = RGBColor.from_string(color)
        styles[style_name].font.bold = True
    header = section.header.paragraphs[0]
    header.text = f"{PROJECT_NAME} | {COURSE} Final Submission"
    header.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    header.runs[0].font.size = Pt(8)
    header.runs[0].font.color.rgb = RGBColor(100, 100, 100)
    footer = section.footer.paragraphs[0]
    footer.text = f"{COURSE} | {SEMESTER} | Evidence current through {EVIDENCE_DATE}"
    footer.alignment = WD_ALIGN_PARAGRAPH.CENTER
    footer.runs[0].font.size = Pt(8)
    footer.runs[0].font.color.rgb = RGBColor(100, 100, 100)
    p = doc.add_paragraph()
    p.style = "Title"
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(title)
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = subtitle.add_run(f"{PROJECT_NAME} | {COURSE} | {SEMESTER}")
    run.italic = True
    run.font.color.rgb = RGBColor(90, 90, 90)
    doc.add_paragraph(f"Submission status: implementation-grounded final package. Team: {TEAM_MEMBERS}. Instructor: {INSTRUCTOR}. Submission deadline: {SUBMISSION_DEADLINE}. Required approvals remain unsigned.")
    return doc


def add_docx_blocks(doc, blocks, diagrams):
    for block in blocks:
        kind = block[0]
        if kind == "h1":
            doc.add_heading(block[1], level=1)
        elif kind == "h2":
            doc.add_heading(block[1], level=2)
        elif kind == "h3":
            doc.add_heading(block[1], level=3)
        elif kind == "p":
            doc.add_paragraph(block[1])
        elif kind == "bullets":
            for item in block[1]:
                doc.add_paragraph(item, style="List Bullet")
        elif kind == "numbers":
            for item in block[1]:
                doc.add_paragraph(item, style="List Number")
        elif kind == "table":
            add_word_table(doc, block[1], block[2])
        elif kind == "image":
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(diagrams[block[1]]), width=Inches(6.2))
            cap = doc.add_paragraph(block[2])
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.runs[0].italic = True
        elif kind == "pagebreak":
            doc.add_page_break()


def pdf_styles():
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("Title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=18, leading=22, textColor=colors.HexColor("#1F4E79"), alignment=TA_CENTER, spaceAfter=10),
        "subtitle": ParagraphStyle("Subtitle", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=9, leading=12, alignment=TA_CENTER, textColor=colors.HexColor("#666666"), spaceAfter=8),
        "h1": ParagraphStyle("H1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=colors.HexColor("#1F4E79"), spaceBefore=10, spaceAfter=5),
        "h2": ParagraphStyle("H2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=colors.HexColor("#2F5597"), spaceBefore=7, spaceAfter=3),
        "h3": ParagraphStyle("H3", parent=base["Heading3"], fontName="Helvetica-Bold", fontSize=9.5, leading=12, textColor=colors.HexColor("#2F5597"), spaceBefore=5, spaceAfter=2),
        "body": ParagraphStyle("Body", parent=base["BodyText"], fontName="Helvetica", fontSize=8.8, leading=11.5, spaceAfter=4),
        "bullet": ParagraphStyle("Bullet", parent=base["BodyText"], fontName="Helvetica", fontSize=8.8, leading=11.5, leftIndent=14, firstLineIndent=-8, bulletIndent=2, spaceAfter=2),
        "caption": ParagraphStyle("Caption", parent=base["BodyText"], fontName="Helvetica-Oblique", fontSize=7.5, leading=9, alignment=TA_CENTER, textColor=colors.HexColor("#666666"), spaceAfter=6),
        "small": ParagraphStyle("Small", parent=base["BodyText"], fontName="Helvetica", fontSize=7.3, leading=9),
    }


def ptext(text):
    return Paragraph(escape(str(text)).replace("\n", "<br/>").replace("  ", "&nbsp;&nbsp;"), pdf_styles()["body"])


def pdf_table(headers, rows):
    styles = pdf_styles()
    data = [[Paragraph(escape(str(h)), ParagraphStyle("th", parent=styles["small"], fontName="Helvetica-Bold", textColor=colors.white)) for h in headers]]
    for row in rows:
        data.append([Paragraph(escape(str(v)), styles["small"]) for v in row])
    table = Table(data, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F4E79")),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#B7C9D6")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F6FA")]),
    ]))
    return table


def add_pdf_blocks(story, blocks, diagrams):
    styles = pdf_styles()
    for block in blocks:
        kind = block[0]
        if kind == "h1":
            story.append(Paragraph(escape(block[1]), styles["h1"]))
        elif kind == "h2":
            story.append(Paragraph(escape(block[1]), styles["h2"]))
        elif kind == "h3":
            story.append(Paragraph(escape(block[1]), styles["h3"]))
        elif kind == "p":
            story.append(ptext(block[1]))
        elif kind == "bullets":
            for item in block[1]:
                story.append(Paragraph("• " + escape(item), styles["bullet"]))
        elif kind == "numbers":
            for index, item in enumerate(block[1], 1):
                story.append(Paragraph(f"{index}. " + escape(item), styles["bullet"]))
        elif kind == "table":
            story.append(pdf_table(block[1], block[2]))
            story.append(Spacer(1, 5))
        elif kind == "image":
            path = diagrams[block[1]]
            with Image.open(path) as img:
                iw, ih = img.size
            max_w, max_h = 6.7 * inch, 5.6 * inch
            scale = min(max_w / iw, max_h / ih)
            story.append(PdfImage(str(path), width=iw * scale, height=ih * scale))
            story.append(Paragraph(escape(block[2]), styles["caption"]))
        elif kind == "pagebreak":
            story.append(PageBreak())


def render_document(filename, title, blocks, diagrams):
    doc = setup_doc(title)
    add_docx_blocks(doc, blocks, diagrams)
    docx_path = OUT / f"{filename}.docx"
    doc.save(docx_path)
    pdf_path = OUT / f"{filename}.pdf"
    styles = pdf_styles()
    story = [Paragraph(escape(title), styles["title"]), Paragraph(f"{PROJECT_NAME} | {COURSE} | {SEMESTER}", styles["subtitle"]), ptext(f"Submission status: implementation-grounded final package. Team: {TEAM_MEMBERS}. Instructor: {INSTRUCTOR}. Submission deadline: {SUBMISSION_DEADLINE}."), Spacer(1, 4)]
    add_pdf_blocks(story, blocks, diagrams)

    def footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#666666"))
        canvas.drawCentredString(letter[0] / 2, 0.35 * inch, f"{COURSE} | {SEMESTER} | Page {doc_obj.page}")
        canvas.restoreState()

    pdf = SimpleDocTemplate(str(pdf_path), pagesize=letter, rightMargin=0.55 * inch, leftMargin=0.55 * inch, topMargin=0.55 * inch, bottomMargin=0.55 * inch)
    pdf.build(story, onFirstPage=footer, onLaterPages=footer)
    return docx_path, pdf_path


def common_status_blocks():
    return [
        ("h1", "Status taxonomy"),
        ("table", ["Status", "Meaning"], [
            ["Implemented", "Present in the integrated codebase and supported by automated evidence."],
            ["Partial", "Some behavior exists, but the full requirement or verification criterion is not complete."],
            ["Deferred", "Not implemented in this release; retained as future scope."],
            ["Unverified", "Implementation may exist or be plausible, but the required evidence was not collected."],
        ]),
    ]


def build_docs():
    diagrams = make_diagrams()
    charter = [
        ("h1", "Project Charter"),
        ("table", ["Template field", "SPECS value"], [["Project Name", PROJECT_NAME], ["Team", TEAM_MEMBERS], ["Course", COURSE], ["Instructor", INSTRUCTOR], ["Semester", SEMESTER], ["Submission Deadline", SUBMISSION_DEADLINE], ["Executive Sponsor", f"{COURSE} course / {INSTRUCTOR} review"], ["Project Manager", "Evan Nguyen and Hong An Tran"], ["Primary Stakeholder(s)", f"{INSTRUCTOR}, {TEAM_MEMBERS}, PC-building end users"], ["Updated / Version", f"{SUBMISSION_DEADLINE} / {DOCUMENT_VERSION}"], ["Customers", "PC builders seeking guided, explainable configuration decisions"]]),
        ("h1", "Project Description / Statement of Work"),
        ("p", "Complete and document the integrated SPECS prototype on the final integration branch, including the React/Vite client, FastAPI service, local PostgreSQL persistence, authenticated saved builds, deterministic compatibility/recommendation logic, and bounded Gemini Advisor integration."),
        ("h1", "1. Project Overview"),
        ("p", "SPECS is an integrated React and FastAPI proof of concept for planning PC builds. It combines a curated catalog, deterministic compatibility checks, recommendations, authenticated saved builds, and a Gemini-backed natural-language Advisor."),
        ("h1", "2. Business Need and Objectives"),
        ("bullets", ["Help a user turn a budget and workload into a coherent PC configuration.", "Make compatibility decisions explainable rather than presenting only a pass/fail result.", "Allow an authenticated user to save, refresh, edit, compare, duplicate, import, and delete builds.", "Demonstrate a bounded AI integration in which Gemini interprets intent but deterministic SPECS logic validates the final build."]),
        ("h1", "3. Scope"),
        ("h2", "3.1 Included in this release"),
        ("bullets", ["React/Vite browser workflow with preferences, recommendation, manual builder, catalog, saved builds, compare, and Advisor screens.", "FastAPI `/api/v1` endpoints for health, components, compatibility, recommendations, saved builds, import, and Advisor.", "Supabase password/OAuth client integration and backend JWT/JWKS verification boundary.", "Local PostgreSQL persistence through SQLAlchemy and Alembic; verified catalog contains 132 components.", "Illustrative demo pricing clearly labeled as non-live and non-retailer-verified."]),
        ("h2", "3.2 Excluded or deferred"),
        ("bullets", ["Production deployment, managed cloud topology, workers, CDN/WAF, observability, payments, retailer checkout, and live retailer prices.", "Administrator CRUD for catalog records and compatibility rule management.", "Read-only public share links, account deletion workflow, and full upgrade recommendation workflow.", "Formal load, availability, recovery, browser-matrix, usability, and security-scan evidence."]),
        ("h1", "4. Stakeholders and Responsibilities"),
        ("table", ["Stakeholder", "Interest / responsibility"], [[TEAM_MEMBERS, "Team implementation, verification, documentation, and submission packaging."], [INSTRUCTOR, f"Evaluates the final documentation and implemented prototype for {COURSE}."], ["End user / PC builder", "Provides preferences, reviews compatibility, and manages saved builds."], ["Supabase", "External authentication and published signing keys; not the application database in local testing."], ["Gemini provider", "Optional natural-language interpretation and explanation; never the compatibility authority."]]),
        ("h1", "5. Milestones and Evidence"),
        ("table", ["Milestone", "Evidence"], [["Integrated application", "Branch `codex/specs-final-integration`; frontend/backend source and tests."], ["Local database initialization", "Database `specs_integration_dev`; Alembic head `20261124_05`; 132 components."], ["Automated verification", f"84 backend tests, 22 frontend tests, 10 safe mocked/signed-out Playwright tests passed on {EVIDENCE_DATE}."], ["Final documentation", f"Documents in `docs/final-submission/`; prepared for the {SUBMISSION_DEADLINE} deadline."]]),
        ("h1", "6. Risks and Mitigations"),
        ("table", ["Risk", "Mitigation / current status"], [["Provider 503/504", "Gemini SDK configured for three bounded retries on 503/504; deterministic fallback remains available for explanations."], ["Illustrative pricing mistaken for live price", "UI and release notes label the fixture as illustrative and non-retailer-verified."], ["Incomplete source specifications", "Compatibility engine returns incomplete/unknown outcomes when required fields are missing."], ["Template mismatch", "Required template sections are mapped; human review remains for course metadata, signatures, and legacy-format presentation."], ["Live credentials unavailable in documentation environment", "No keys or passwords are included; live Supabase/Gemini E2E evidence is not claimed."]]),
        ("h1", "7. Approval and Human Review"),
        ("h1", "Communication Plan"),
        ("table", ["What is communicated", "When", "Audience", "Method"], [["Integration status, blockers, and test evidence", "At milestone completion", f"{INSTRUCTOR} and project reviewer", "Final documentation and repository evidence"], ["Provider/database configuration changes", "Before local test execution", f"{TEAM_MEMBERS} / reviewer", "README and environment instructions without secrets"], ["Release limitations and deferred work", "At submission", f"{INSTRUCTOR} and evaluator", "Release Notes and Submission Checklist"]]),
        ("h1", "Change Management / Issue Management"),
        ("p", "Changes are made on the integration branch, verified with the relevant automated tests, and recorded in the final documentation. Application code changes remain scoped to the requested integration behavior. Open limitations are classified as partial, deferred, or unverified rather than silently removed."),
        ("h1", "Project Team Roles and Responsibilities"),
        ("table", ["Team member", "Documented contribution", "Evidence-supported responsibility"], [["Evan Nguyen", "AI Advisor API and frontend integration, deterministic advisor boundary, build workflow and catalog/recommendation integration", "Implementation and integration work reflected in Git history; avoid treating this as an exclusive formal role."], ["Hong An Tran", "Supabase token verification, PostgreSQL/RLS and migration/import safety, test isolation, and Supabase setup documentation", "Authentication, database, importer, and test-infrastructure work reflected in Git history; avoid treating this as an exclusive formal role."]]),
        ("h1", "Stakeholder Roles and Responsibilities"),
        ("table", ["Stakeholder", "Role", "Responsibilities"], [[INSTRUCTOR, "Evaluator", f"Confirm {COURSE} rubric, templates, required metadata, and submission acceptance."], ["PC-building end user", "Customer representative", "Assess clarity of workflows, compatibility explanations, and saved-build behavior."]]),
        ("h1", "Sign-off"),
        ("table", ["Approver", "Signature", "Date"], [[TEAM_MEMBERS, "________________________________", "____________"], [INSTRUCTOR, "________________________________", "____________"]]),
        ("p", f"Signatures and approvals remain intentionally blank. Before the {SUBMISSION_DEADLINE} deadline, the team should confirm any instructor-required cover pages and exact professor template headings. No credentials or private environment values belong in the submission package."),
    ]
    srs = [
        ("h1", "Document Control and Revision History"),
        ("table", ["Version", "Primary authors", "Description", "Date completed"], [[DOCUMENT_VERSION, TEAM_MEMBERS, f"Implementation-grounded SRS aligned to the supplied IEEE/CxOne reference structure for {COURSE}, {SEMESTER}.", SUBMISSION_DEADLINE]]),
        ("h1", "1. Introduction"),
        ("h2", "1.1 Purpose"),
        ("p", "This Software Requirements Specification records the requirements that are supported by the integrated SPECS codebase and distinguishes implemented behavior from partial, deferred, and unverified expectations."),
        ("h2", "1.2 Scope"),
        ("p", "SPECS is a browser-based PC build planning application. A user can browse a normalized catalog, generate or manually assemble a build, inspect deterministic compatibility explanations, save builds under a verified Supabase identity, compare builds, import a device build from browser storage, and submit a natural-language brief to the Advisor."),
        ("h2", "1.3 Definitions, Acronyms, and Abbreviations"),
        ("table", ["Term", "Definition"], [["SPECS", "The PC build planning application documented here."], ["FR / NFR", "Functional requirement / nonfunctional requirement."], ["RLS", "PostgreSQL row-level security."], ["Advisor", "Natural-language build request feature backed by Gemini and deterministic validation."], ["Illustrative price", "A demo fixture value that is not a live retailer price."]]),
        ("h2", "1.4 References"),
        ("bullets", ["Reqs.txt, functional requirements FR-01 through FR-23 and nonfunctional requirements NFR-01 through NFR-20.", "Integrated source under `src/` and `backend/` on `codex/specs-final-integration`.", "Alembic migrations through revision `20261124_05` and verified local catalog import.", "Professor-provided Software Requirements Specification template supplied under `docs/reference-templates/SoftwareRequirementsSpecification.doc` and CxOne/RUP reference materials."] ),
        ("h2", "1.5 Overview"),
        ("p", "Section 2 describes the product context, users, interfaces, constraints, and dependencies. Section 3 records functional, nonfunctional, interface, database, and status information. The status taxonomy distinguishes implementation evidence from deferred or unverified criteria."),
        ("h1", "2. Overall Description"),
        ("h2", "2.1 Product Perspective"),
        ("p", "The implemented product is a local modular web application: React/Vite in the browser, FastAPI as the versioned API, SQLAlchemy/Alembic for PostgreSQL persistence, Supabase for authentication/JWKS, and Gemini as an optional Advisor provider."),
        ("h3", "2.1.1 System Interfaces"),
        ("p", "The frontend calls `/api/v1` through the Vite development proxy. The backend exposes health, components, compatibility, builds, and Advisor routes. Supabase supplies browser sessions and published signing keys; Gemini supplies constrained function-call interpretation."),
        ("h3", "2.1.2 User Interfaces"),
        ("p", "Implemented screens include landing/auth, preferences, generating, recommendation/build workspace, catalog, manual builder, saved builds, compare, and AI Advisor."),
        ("h3", "2.1.3 Hardware Interfaces"),
        ("p", "No direct hardware interface is required. Device import reads a browser-provided build payload; the application does not probe hardware."),
        ("h3", "2.1.4 Software Interfaces"),
        ("p", "React, Vite, FastAPI, SQLAlchemy, Alembic, PostgreSQL, Supabase JavaScript client, PyJWT, and google-genai are the implemented software interfaces/dependencies."),
        ("h3", "2.1.5 Communications Interfaces"),
        ("p", "Local browser/API communication uses HTTP on loopback during development. External Supabase/Gemini calls use their SDK HTTPS connections when configured."),
        ("h3", "2.1.6 Memory Constraints"),
        ("p", "No measured memory budget is claimed; the application uses the browser, Python process, and PostgreSQL defaults of the local environment."),
        ("h3", "2.1.7 Operations"),
        ("p", "A developer starts Uvicorn and Vite separately, runs Alembic and the catalog importer once per database, then uses the browser workflows."),
        ("h3", "2.1.8 Site Adaptation Requirements"),
        ("p", "Local configuration requires a PostgreSQL database, Supabase frontend/backend settings for real authentication, and a Gemini API key for real Advisor requests. Secrets remain outside this package."),
        ("h2", "2.2 Product Functions"),
        ("bullets", ["Catalog browsing and provenance display; manual and generated build configuration; compatibility checks and explanations; replacement candidates; saved-build management; comparison; device import; and AI Advisor." ]),
        ("h2", "2.3 User Characteristics"),
        ("p", "The primary user is a PC builder with enough familiarity to provide a workload and budget. The prototype is designed to guide first-time builders but no formal usability study is claimed."),
        ("h2", "2.4 Constraints"),
        ("bullets", ["Catalog specifications are incomplete for some rules; the engine reports unknown/incomplete outcomes.", "Displayed prices are illustrative fixture values, not live retailer offers.", "Authentication depends on Supabase and Advisor behavior depends on Gemini provider availability.", "Production deployment, administration, sharing, payments, and recovery are outside this release."]),
        ("h2", "2.5 Assumptions and Dependencies"),
        ("p", "The local integration environment uses PostgreSQL 18, database `specs_integration_dev`, Alembic head `20261124_05`, and 132 imported components. External provider configuration is assumed only where explicitly stated."),
        ("h2", "2.6 Apportioning of Requirements"),
        ("p", "FR-16, FR-18, FR-19 and portions of FR-17/NFR-07/NFR-16 remain deferred. Performance, availability, recovery, browser-matrix, and user-study criteria remain unverified unless explicitly marked implemented below."),
        ("h1", "3. Specific Requirements"),
        ("h2", "3.1 Functional Requirements Status"),
        ("table", ["ID", "Requirement summary", "Status", "Evidence / limitation"], [
            ["FR-01", "Browse, search/filter, and view components/specifications", "Implemented", "Catalog UI and GET `/components`; 132-record catalog."],
            ["FR-02", "Manually create a complete or partial build", "Implemented", "Manual builder supports catalog categories and selection."],
            ["FR-03", "Calculate estimated total cost", "Implemented", "Frontend metrics use illustrative catalog prices."],
            ["FR-04", "Evaluate compatibility after changes", "Implemented", "Compatibility API and UI refresh path."],
            ["FR-05", "Detect specified compatibility problems", "Partial", "Implemented rules cover documented fields; unsupported/missing data remains incomplete."],
            ["FR-06", "Explain incompatibility and affected components", "Implemented", "Rule results include explanations and affected IDs."],
            ["FR-07", "Recommend compatible replacements", "Implemented", "Replacement panel filters compatible catalog candidates."],
            ["FR-08", "Specify budget, workload, storage, network and preferences", "Partial", "Budget, workload, and storage are supported; network and other preferences are not fully evidenced as independent constraints."],
            ["FR-09", "Generate a complete constrained configuration", "Implemented", "Deterministic recommendation endpoint."],
            ["FR-10", "Optimize by budget, compatibility, workload, power and value", "Implemented", "Recommendation tool scores catalog candidates and revalidates."],
            ["FR-11", "Support five workload profiles", "Implemented", "gaming, development, content_creation, productivity, general."],
            ["FR-12", "Explain major automatic selections", "Partial", "Recommendation exposes structured details; full human-facing per-part narrative is limited."],
            ["FR-13", "Modify generated configuration and recheck", "Implemented", "Replacement and compatibility workflows."],
            ["FR-14", "Compare at least two builds", "Partial", "Compare UI exists; estimated performance/upgradeability are not complete metrics."],
            ["FR-15", "Registered users save/rename/duplicate/update/delete", "Implemented", "Authenticated builds API and UI; verified local schema."],
            ["FR-16", "Generate read-only share link", "Deferred", "No share-link endpoint or snapshot model."],
            ["FR-17", "Enter existing configuration for upgrades", "Partial", "Device import/manual builder exist; dedicated upgrade recommendation flow is not complete."],
            ["FR-18", "Administrator component CRUD", "Deferred", "No admin API/UI."],
            ["FR-19", "Administrator compatibility/performance management", "Deferred", "No admin rule-management surface."],
            ["FR-20", "Prevent unauthorized private-build access", "Implemented", "JWT verification plus owner-scoped repository/API checks; cross-user live evidence not rerun."],
            ["FR-21", "Display source/last-updated dates", "Partial", "Catalog provenance is stored; live price freshness is not available."],
            ["FR-22", "Natural-language build request", "Implemented", "Gemini Advisor endpoint and UI; provider credentials required."],
            ["FR-23", "Validate AI build deterministically", "Implemented", "Advisor tool invokes deterministic recommendation and compatibility validation."],
        ]),
        ("h2", "3.2 Nonfunctional Requirements Status"),
        ("table", ["ID", "Category", "Status", "Evidence / limitation"], [
            ["NFR-01", "Compatibility performance", "Unverified", "No 100-modification timing study."], ["NFR-02", "Optimization performance", "Unverified", "No 50-request performance study."], ["NFR-03", "API performance/load", "Unverified", "No 100-concurrent-user load test."], ["NFR-04", "Compatibility accuracy", "Partial", "Automated rule tests exist; 100-case criterion not established."], ["NFR-05", "Optimization correctness", "Partial", "Automated recommendation tests pass; 100-scenario criterion not established."], ["NFR-06", "Reliability", "Unverified", "No 1,000-request reliability run."], ["NFR-07", "Availability", "Deferred", "No production availability deployment or seven-day evidence."], ["NFR-08", "Security", "Partial", "Supabase JWT verification and owner checks implemented; full scans/HTTPS deployment not verified."], ["NFR-09", "Privacy", "Partial", "Stored fields are limited; account deletion evidence absent."], ["NFR-10", "Usability", "Unverified", "No representative-user study."], ["NFR-11", "Accessibility", "Unverified", "No complete keyboard/manual accessibility verification or documented zero-critical-violation run."], ["NFR-12", "Browser compatibility", "Unverified", "Chromium evidence only; Edge/Firefox/mobile matrix not run."], ["NFR-13", "Maintainability", "Partial", "Tests and modular source are present, but the 80% coverage, formatter, linter, and CI criteria are not all evidenced."], ["NFR-14", "Deployability", "Partial", "Verified local instructions; no clean-environment 15-minute study."], ["NFR-15", "Data integrity", "Partial", "Constraints and persistence tests exist; concurrency criterion not established."], ["NFR-16", "Recoverability", "Deferred", "No backup/restore workflow."], ["NFR-17", "Explainability", "Partial", "Structured recommendation details and deterministic explanation; 100% per-component criterion not established."], ["NFR-18", "AI safety", "Partial", "Deterministic validation is implemented, but the required 50-request evidence set is not established."], ["NFR-19", "Price transparency", "Partial", "Illustrative pricing is labeled; the required dataset last-updated date on every price page is not established."], ["NFR-20", "Scalability", "Unverified", "No 100-to-300 catalog benchmark."],
        ]),
        ("h2", "3.3 External Interface Requirements"),
        ("h3", "3.3.1 User Interfaces"),
        ("p", "The browser UI exposes the implemented workflow screens and user-safe error states described in the Use-Case Specification."),
        ("h3", "3.3.2 Hardware Interfaces"),
        ("p", "No direct hardware interface is implemented."),
        ("h3", "3.3.3 Software Interfaces"),
        ("p", "The API contracts are JSON endpoints under `/api/v1`; authentication uses Supabase sessions/JWKS; Gemini is accessed through google-genai."),
        ("h3", "3.3.4 Communications Interfaces"),
        ("p", "Vite proxies `/api` to Uvicorn on localhost. External provider communication is SDK-managed HTTPS."),
        ("h2", "3.4 Software Product Features"),
        ("h3", "3.4.1 Catalog and Build Features"),
        ("p", "Purpose: allow a builder to browse, configure, score, validate, modify, save, and compare builds. Stimulus/response sequences and associated FR-01 through FR-15 are documented in the Use-Case Specification."),
        ("h3", "3.4.2 AI Advisor Feature"),
        ("p", "Purpose: translate natural-language requirements into structured constraints while preserving deterministic recommendation and compatibility validation. Associated requirements: FR-22 and FR-23."),
        ("h2", "3.5 Performance Requirements"),
        ("p", "The source requirements define timing targets in NFR-01 through NFR-03 and NFR-20. This release does not claim measured compliance; no invented performance metrics are included."),
        ("h2", "3.6 Design Constraints"),
        ("p", "The implementation uses React/Vite, FastAPI, Python, SQLAlchemy, Alembic, PostgreSQL, Supabase token verification, and a deterministic compatibility/recommendation boundary. AI output may not bypass validation."),
        ("h2", "3.7 Software System Attributes"),
        ("h3", "3.7.1 Reliability"), ("p", "Provider failures are converted to safe Advisor responses; database and validation errors are handled at API boundaries. Formal reliability targets remain unverified."),
        ("h3", "3.7.2 Availability"), ("p", "No production availability claim is made."),
        ("h3", "3.7.3 Security"), ("p", "JWT signature, issuer, audience, expiry, and subject are verified; saved-build access is owner-scoped; secrets are environment-backed."),
        ("h3", "3.7.4 Maintainability"), ("p", "The code is divided into API, application, domain, repository, model, and security modules with automated tests."),
        ("h2", "3.8 Logical Database Requirements"),
        ("p", "The implemented schema contains `components`, `users`, `builds`, `build_items`, and `alembic_version`. Foreign keys, uniqueness constraints, positive quantities, owner relationships, provenance, and price labeling are implemented."),
        ("h2", "3.9 Other Requirements"),
        ("bullets", ["The verified local database is PostgreSQL `specs_integration_dev` at `127.0.0.1:5432`; this document does not include credentials.", "The imported catalog contains 132 components and uses illustrative demo pricing rather than live retailer prices.", "Supabase provides authentication/JWKS only in the local integration setup; application persistence is local PostgreSQL.", "The Gemini API is an external dependency and may return transient 503/504 failures; bounded SDK retries are implemented."]),
    ] + common_status_blocks()
    use_cases = [
        ("h1", "Revision History"),
        ("table", ["Date", "Version", "Description", "Authors"], [[SUBMISSION_DEADLINE, DOCUMENT_VERSION, f"Consolidated implemented use cases and diagrams from the integrated codebase for {COURSE}, {SEMESTER}.", TEAM_MEMBERS]]),
        ("h1", "1. Use-Case Model Overview"),
        ("p", "This document consolidates the implemented SPECS use cases. Each detailed flow identifies the actor stimulus, system response, alternative outcomes, preconditions, postconditions, special requirements, and extension points required by the supplied RUP use-case reference structure."),
        ("h1", "2. Actors"),
        ("table", ["Actor", "Role"], [["Builder", "Uses the browser workflow to plan and manage PC builds."], ["Authenticated user", "Builder with a verified Supabase session who can persist private builds."], ["Supabase Auth", "Issues sessions and publishes signing keys used by the backend verifier."], ["Gemini provider", "Interprets natural-language intent through a constrained function call."], ["Catalog source", "Supplies the imported component dataset; not a live retailer feed."]]),
        ("h1", "3. Use-Case Catalogue"),
        ("table", ["ID", "Use case", "Primary actor", "Outcome"], [["UC-01", "Browse catalog", "Builder", "Component list/detail is displayed."], ["UC-02", "Generate recommendation", "Builder", "A compatible catalog-backed build is returned or a safe infeasible response is shown."], ["UC-03", "Build manually and check compatibility", "Builder", "Selected components and rule explanations are shown."], ["UC-04", "Save and manage build", "Authenticated user", "Build is created, refreshed, edited, renamed, duplicated, imported, compared, or deleted."], ["UC-05", "Sign in/out", "Builder", "Supabase session controls access to private-build routes."], ["UC-06", "Use AI Advisor", "Builder", "Natural-language input becomes deterministic validated constraints."], ["UC-07", "Import device build", "Builder", "Browser device-build data can be reviewed and imported."], ["UC-08", "Run local catalog initialization", "Developer", "Alembic schema and 132 catalog records are prepared for local testing."]]),
        ("h1", "4. Detailed Use Cases"),
        ("h2", "4.1 Flow of Events and Basic Flow"),
        ("p", "The following numbered flows are the implemented basic flows. Alternative flows, special requirements, preconditions, postconditions, and extension points are consolidated in Sections 5 through 8."),
        ("h2", "UC-01 Browse catalog"),
        ("numbers", ["User opens Catalog.", "Frontend requests `/api/v1/components` through the Vite proxy.", "Backend returns paged catalog records and provenance fields.", "User opens a record or selects it for a manual build."]),
        ("h2", "UC-02 Generate recommendation"),
        ("numbers", ["User enters budget, workload, storage, and optional preferences.", "Frontend posts `/api/v1/builds/recommend`.", "Recommendation tool filters and scores catalog records.", "Compatibility engine revalidates the selected set.", "Frontend displays the build, illustrative total, and compatibility status." ]),
        ("h2", "UC-04 Save and manage build"),
        ("numbers", ["User signs in through Supabase.", "Frontend obtains a bearer token for API calls.", "Backend verifies issuer, audience, signature, expiry, and subject.", "Repository upserts the user and owner-scoped build/items in PostgreSQL.", "Refresh reloads only the authenticated user’s saved builds." ]),
        ("h2", "UC-06 Use AI Advisor"),
        ("numbers", ["User enters a natural-language brief.", "Backend calls Gemini with the `recommend_build` function declaration.", "Gemini returns structured arguments; Pydantic validates them.", "The deterministic recommendation and compatibility logic produces the actual build.", "Provider failure yields `status=unavailable`; no unvalidated AI build is shown." ]),
        ("h1", "5. Special Requirements"),
        ("bullets", ["Authenticated saved-build use cases require a valid Supabase bearer token and owner-scoped access.", "AI Advisor use cases must pass deterministic recommendation and compatibility validation before a build is shown.", "Catalog prices must be labeled illustrative; missing specifications must not be presented as verified compatibility.", "Provider failures must produce a safe unavailable outcome without exposing credentials or provider error details."]),
        ("h1", "6. Preconditions"),
        ("table", ["Use case group", "Preconditions"], [["Catalog and manual build", "Backend is running and catalog has been initialized."], ["Recommendation and Advisor", "Backend is running; catalog contains usable records; Gemini credentials are required for live Advisor use."], ["Saved-build management", "User has an active Supabase session and backend can verify its token."], ["Local initialization", "Local PostgreSQL target is verified as `specs_integration_dev` before migrations/import."]]),
        ("h1", "7. Postconditions"),
        ("table", ["Use case group", "Postconditions"], [["Catalog/build", "The UI displays records, selected components, compatibility status, or a safe error."], ["Recommendation/Advisor", "Only deterministic-tool-validated recommendations are displayed."], ["Saved-build management", "Owner-scoped data is persisted or the user receives a safe failure state."], ["Local initialization", "Alembic is at `20261124_05` and the catalog contains 132 components."]]),
        ("h1", "8. Extension Points and Alternative Flows"),
        ("table", ["Extension point", "Implemented alternative"], [["Catalog unavailable", "Frontend shows an error and exposes retry."], ["Compatibility incomplete", "System reports unknown/incomplete rules instead of passing silently."], ["Provider timeout/503/504", "Advisor returns unavailable after bounded SDK retry behavior."], ["Expired session", "Frontend signs out and shows session-expired recovery."], ["Existing device build", "Device import prompt allows import or skip."]]),
        ("h1", "9. Activity Diagrams"),
        ("image", "use-case", "Figure 1. Implemented actors and system use cases."),
        ("image", "activity-build", "Figure 1. Implemented build-generation activity."),
        ("image", "activity-saved", "Figure 2. Implemented saved-build activity."),
        ("h1", "10. ER Diagram"),
        ("image", "er", "Figure 4. Implemented persistence entities and relationships."),
    ]
    sds = [
        ("h1", "Document Control and Revision History"),
        ("table", ["Version", "Primary authors", "Description", "Date completed"], [[DOCUMENT_VERSION, TEAM_MEMBERS, f"Implementation-grounded design specification aligned to the supplied CxOne design structure for {COURSE}, {SEMESTER}.", SUBMISSION_DEADLINE]]),
        ("h1", "1. Introduction"),
        ("h2", "1.1 System Overview"),
        ("p", "SPECS is a local modular web application with a React/Vite browser client, FastAPI API, deterministic domain services, SQLAlchemy persistence, and external Supabase/Gemini adapters."),
        ("h2", "1.2 Design Map"),
        ("p", "The architecture and deployment diagrams describe the system boundary; component and class diagrams describe implementation decomposition; the ER diagram describes persistence; and the Advisor sequence describes a key external-provider interaction."),
        ("h2", "1.3 Supporting Materials"),
        ("bullets", ["Reqs.txt and the final Software Requirements Specification.", "Backend source under `backend/app/`, migrations under `backend/alembic/`, and frontend source under `src/`.", "Use-Case Specification and verified test results in this final package."]),
        ("h2", "1.4 Definitions and Acronyms"),
        ("p", "API means application programming interface; RLS means PostgreSQL row-level security; JWKS means JSON Web Key Set; and Advisor means the constrained Gemini-backed natural-language build feature."),
        ("h1", "2. Design Considerations"),
        ("h2", "2.1 Assumptions"),
        ("bullets", ["The local developer has Node.js, Python, PostgreSQL, and configured provider credentials when real integrations are required.", "The catalog source and illustrative pricing fixture are acceptable for this course prototype.", "The deterministic compatibility/recommendation layer remains authoritative over model output."]),
        ("h2", "2.2 Constraints"),
        ("bullets", ["No production cloud deployment is implemented or claimed.", "Some catalog specifications are missing; rule results may be incomplete/unknown.", "Authentication and Gemini are external service dependencies.", "No database changes may target `specs_dev` or a remote database during local setup."]),
        ("h2", "2.3 System Environment"),
        ("p", "Verified local environment: Windows PowerShell, Python 3.12.10 with `backend/.venv`, Node.js 24.21.0, npm 11.19.0, PostgreSQL 18.6, local database `specs_integration_dev`, Uvicorn on port 8000, and Vite development server on port 5173 by default."),
        ("h2", "2.4 Design Methodology"),
        ("p", "The implementation favors a modular monolith with narrow boundaries, explicit Pydantic request/response models, deterministic domain logic, repository persistence, and isolated automated tests."),
        ("h2", "2.5 Risks and Volatile Areas"),
        ("p", "Provider availability, source-data completeness, and future template/rubric changes are volatile. Bounded SDK retries, deterministic fallbacks, explicit incomplete outcomes, and a submission checklist mitigate these risks."),
        ("h1", "3. Design Goals and Boundaries"),
        ("p", "The implemented design is a modular monolith with a React/Vite browser client, FastAPI application boundary, application services, deterministic domain rules, SQLAlchemy repositories/models, Alembic migrations, and narrow external adapters. The October architecture proposal is not treated as the deployed architecture."),
        ("h1", "4. Architecture"),
        ("image", "logical", "Figure 1. Implemented logical architecture."),
        ("h2", "4.1 System context"),
        ("image", "context", "Figure 2. Actual system context and external dependencies."),
        ("h1", "5. Deployment Architecture"),
        ("image", "deployment", "Figure 3. Verified local deployment topology."),
        ("p", "Local startup uses two PowerShell terminals: Uvicorn serves FastAPI on 127.0.0.1:8000 and Vite serves the React application on its development port, proxying `/api` to the backend. PostgreSQL 18 runs locally at 127.0.0.1:5432. Supabase Auth/JWKS and Gemini remain external provider dependencies when real credentials are configured."),
        ("h1", "6. Component Design"),
        ("image", "components", "Figure 4. Implemented component relationships."),
        ("h1", "7. Data Design"),
        ("image", "class", "Figure 5. Core class/entity relationships."),
        ("image", "er", "Figure 6. PostgreSQL entity relationship view."),
        ("p", "The verified migration head is `20261124_05`. Tables are `components`, `users`, `builds`, `build_items`, and `alembic_version`. The component table stores structured JSON specifications, source provenance, and explicit price provenance. Saved builds reference users and selected components through build items with uniqueness and positive-quantity constraints."),
        ("h1", "8. High Level Design and Key Sequences"),
        ("image", "sequence-advisor", "Figure 7. AI Advisor request sequence."),
        ("image", "sequence-saved", "Figure 8. Authenticated saved-build persistence sequence."),
        ("h2", "8.1 Saved-build sequence"),
        ("p", "The frontend obtains the current Supabase session token, the backend verifies it, owner-scopes repository operations, and persists build/item changes transactionally through SQLAlchemy. The frontend can then reload the owner’s builds after refresh."),
        ("h1", "9. Low Level Design and Security"),
        ("bullets", ["Supabase publishes authentication tokens; the backend verifies asymmetric signatures against the project JWKS, plus issuer, audience, expiration, and subject.", "Private build routes require a bearer token and owner-scoped data access.", "Application tables use PostgreSQL row-level security migrations; the intended application access path is FastAPI/SQLAlchemy.", "Secrets are environment-backed and excluded from the documentation package."]),
        ("h1", "10. External Integration Design"),
        ("table", ["Integration", "Implemented behavior", "Failure behavior"], [["Supabase Auth", "Frontend sign-in/session; backend JWKS verification.", "User sees authentication error; API returns 401 for invalid tokens."], ["Gemini", "Function-calling request constrained to `recommend_build`; deterministic validation follows.", "SDK retries 503/504 three times; service returns unavailable without a build."], ["TechFuelHQ import", "Importer downloads and validates catalog source, coolers, and demo pricing fixture.", "Import fails before writes for invalid database targets or malformed identities."], ["Local PostgreSQL", "Alembic-managed schema and persisted application state.", "Database/API errors are surfaced as safe request failures; no remote DB is used for local integration."]]),
        ("h1", "11. User Interface Design and Technical Limitations"),
        ("bullets", ["No production infrastructure or deployment artifact is claimed.", "No live retailer pricing, payment, admin management, public sharing, account deletion, or backup/restore service is implemented.", "Some compatibility fields are absent in source data; the engine reports incomplete/unknown outcomes rather than inventing certainty."]),
    ]
    trace_rows = [
        ["FR-01", "Implemented", "TC-002", "Passed", "Catalog list/detail tests cover paged records, filters, and missing-record behavior."],
        ["FR-02", "Implemented", "TC-003, TC-011", "Passed", "Manual-builder and browser-flow evidence covers component selection."],
        ["FR-03", "Implemented", "TC-004, TC-011", "Passed", "Recommendation and UI metrics calculate totals from illustrative catalog prices."],
        ["FR-04", "Implemented", "TC-003, TC-011", "Passed", "Compatibility checks run for rule fixtures and manual changes."],
        ["FR-05", "Implemented", "TC-003", "Passed", "Documented compatibility-rule tests cover supported rule fields; incomplete source data remains possible."],
        ["FR-06", "Implemented", "TC-003", "Passed", "Rule results include explanations and affected component IDs."],
        ["FR-07", "Implemented", "TC-003", "Passed", "Replacement candidates are filtered through compatibility-aware catalog logic."],
        ["FR-08", "Partial", "TC-004", "Passed", "Budget, workload, and storage are exercised; network and other preferences are not fully evidenced as independent constraints."],
        ["FR-09", "Implemented", "TC-004", "Passed", "Recommendation scenarios return catalog-backed configurations or safe infeasible results."],
        ["FR-10", "Implemented", "TC-004", "Passed", "Recommendation tests cover budget, workload, storage, power, and compatibility scoring behavior."],
        ["FR-11", "Implemented", "TC-004", "Passed", "Five workload profiles are represented in the recommendation contract and tests."],
        ["FR-12", "Partial", "TC-004", "Passed", "Structured selection details exist; full human-facing explanation for every major component is not established."],
        ["FR-13", "Implemented", "TC-003, TC-011", "Passed", "Manual edits and compatibility refresh are covered by backend/browser tests."],
        ["FR-14", "Partial", "TC-011", "Passed", "Compare workflow exists; estimated performance, power, and upgradeability metrics are incomplete."],
        ["FR-15", "Implemented", "TC-005, TC-011", "Passed", "Persistence API tests and mocked browser flow cover save, refresh, edit, rename, duplicate, import, compare, and delete paths."],
        ["FR-16", "Deferred", "None", "Not tested", "No public share-link endpoint or snapshot model is implemented."],
        ["FR-17", "Partial", "TC-011", "Passed", "Device import/manual editing exist; dedicated upgrade-recommendation flow is incomplete."],
        ["FR-18", "Deferred", "None", "Not tested", "No administrator component CRUD API or UI is implemented."],
        ["FR-19", "Deferred", "None", "Not tested", "No administrator rule/performance-management surface is implemented."],
        ["FR-20", "Partial", "TC-005, TC-006, TC-011", "Passed", "JWT and owner-scoped checks are tested; live cross-user browser/API verification remains unverified."],
        ["FR-21", "Partial", "TC-002", "Passed", "Catalog provenance is stored and exposed; complete source-date presentation on every price/specification view is not established."],
        ["FR-22", "Implemented", "TC-007, TC-009", "Passed", "Advisor tests verify constrained function-call interpretation using deterministic fakes."],
        ["FR-23", "Implemented", "TC-007, TC-008, TC-009", "Passed", "Advisor output is validated by deterministic recommendation and compatibility logic before presentation."],
        ["NFR-01", "Unverified", "None", "Not tested", "No 100-modification, 95th-percentile timing study."],
        ["NFR-02", "Unverified", "None", "Not tested", "No 50-request optimization timing study."],
        ["NFR-03", "Unverified", "None", "Not tested", "No 100-concurrent-user load test."],
        ["NFR-04", "Partial", "TC-003", "Passed", "Rule tests pass, but the required 100-case accuracy set is not established."],
        ["NFR-05", "Partial", "TC-004", "Passed", "Recommendation scenarios pass, but the required 100-scenario criterion is not established."],
        ["NFR-06", "Unverified", "None", "Not tested", "No 1,000-request reliability run."],
        ["NFR-07", "Deferred", "None", "Not tested", "No production availability deployment or seven-day health-check evidence."],
        ["NFR-08", "Partial", "TC-005, TC-006", "Passed", "JWT/owner checks are tested; full HTTPS, password-handling, and vulnerability-scan criteria are not verified here."],
        ["NFR-09", "Partial", "None", "Not tested", "Stored fields are limited, but account deletion/anonymization evidence is absent."],
        ["NFR-10", "Unverified", "None", "Not tested", "No representative-user usability study."],
        ["NFR-11", "Unverified", "None", "Not tested", "No complete keyboard/manual accessibility verification or documented zero-critical-violation run."],
        ["NFR-12", "Unverified", "TC-011", "Passed", "Chromium-only browser evidence exists; Edge, Firefox, mobile widths, and full matrix remain unverified."],
        ["NFR-13", "Partial", "TC-001 through TC-012", "Passed", "Tests pass, but the required 80% coverage, formatter, linter, and CI checks are not all evidenced."],
        ["NFR-14", "Partial", "TC-001", "Passed", "Local startup/health path is documented and verified; clean-environment 15-minute criterion is not measured."],
        ["NFR-15", "Partial", "TC-005", "Passed", "Persistence constraints and rollback paths are tested; concurrent-update criterion is not established."],
        ["NFR-16", "Deferred", "None", "Not tested", "No backup/restore workflow or recovery test."],
        ["NFR-17", "Partial", "TC-004", "Passed", "Structured recommendation details exist; the required per-component explanation criterion is not established for 100% of builds."],
        ["NFR-18", "Partial", "TC-007, TC-008, TC-009", "Passed", "Deterministic validation is implemented and tested; the required 50-request evidence set is not established."],
        ["NFR-19", "Partial", "TC-004, TC-011", "Passed", "Illustrative pricing is labeled; the required dataset last-updated date on every price page is not established."],
        ["NFR-20", "Unverified", "None", "Not tested", "No 100-to-300 catalog scalability benchmark."],
    ]
    test_plan = [
        ("h1", "Document Control and Revision History"),
        ("table", ["Version", "Primary authors", "Description", "Date completed"], [[DOCUMENT_VERSION, TEAM_MEMBERS, f"Implementation-grounded QA plan aligned to the supplied CxOne test-plan structure for {COURSE}, {SEMESTER}.", SUBMISSION_DEADLINE]]),
        ("h1", "1. Introduction"),
        ("h2", "1.1 Purpose"),
        ("p", "This Test Plan defines how the integrated SPECS application is verified, what evidence is accepted, and which professor-specified quality criteria remain unverified."),
        ("h2", "1.2 Scope"),
        ("p", "Scope includes backend APIs/domain rules, frontend state/mapping, browser workflows, local database initialization evidence, authentication boundaries, saved builds, and Advisor behavior. Live provider tests, production operations, and formal performance studies are excluded from the verified run unless explicitly stated."),
        ("h1", "2. Test Objectives"),
        ("bullets", ["Verify implemented functional requirements without inventing behavior.", "Detect regressions in catalog, compatibility, recommendation, authentication, saved-build, and Advisor paths.", "Record accurate pass/not-run evidence for the final submission."]),
        ("h1", "3. Test Strategy"),
        ("p", "Testing combines backend unit/API tests, frontend unit tests, and safe browser journeys. Database-focused backend tests isolate to in-memory SQLite; the documented local PostgreSQL database was initialized separately and verified with 132 components. Live Supabase/Gemini tests are not claimed in this package."),
        ("h1", "4. Test Environment"),
        ("table", ["Area", "Verified environment"], [["Backend", "Python 3.12.10, backend/.venv, pytest 8.3.4, FastAPI/SQLAlchemy/Alembic dependencies."], ["Frontend", "Node.js 24.21.0, npm 11.19.0, installed package lock, Node test runner."], ["Browser", "Playwright 1.57.0 test runner with Chromium; Chromium browser version was not independently recorded; mocked/signed-out tests only."], ["Database", "PostgreSQL 18.6 at 127.0.0.1:5432, database specs_integration_dev, Alembic 20261124_05, 132 components."], ["External providers", "Supabase/Gemini credentials are not included; no billable live request was made for this documentation run."]]),
        ("h1", "5. Requirements Traceability Matrix"),
        ("p", "Each requirement is mapped individually. Test IDs refer to the representative procedures in the Test Case Specification; a passed test does not imply that an unmeasured quantitative criterion was satisfied."),
        ("table", ["Requirement ID", "Status", "Applicable test ID(s)", "Test outcome", "Evidence or limitation"], trace_rows),
        ("h1", "6. Automated Test Inventory"),
        ("table", ["Suite", "Command", "Verified result"], [["Backend", "`backend\\.venv\\Scripts\\python -m pytest backend\\tests -q`", "84 passed"], ["Frontend", "`npm test`", "22 passed"], ["Mocked/signed-out E2E", "`npx playwright test e2e/frontend-flows.spec.js e2e/signed-out.spec.js`", "10 passed"], ["Live provider E2E", "Not run", "Requires credentials and would exercise external services; no result claimed"]]),
        ("h1", "7. Test Scope and Deliverables"),
        ("table", ["Deliverable", "Location / evidence"], [["Test cases", "06_SPECS_Test_Cases.docx/.pdf and test source files."], ["Test results", "07_SPECS_Test_Results.docx/.pdf plus editable Excel summaries."], ["Defect/issue evidence", "No unresolved defects were asserted; limitations are recorded in release notes."], ["Traceability", "This document and the Software Requirements Specification."]]),
        ("h1", "8. Staffing and Roles"),
        ("table", ["Team member / reviewer", "Responsibility"], [[TEAM_MEMBERS, "Run automated suites, triage failures, maintain evidence, and prepare artifacts."], [INSTRUCTOR, "Review completeness, rubric alignment, and human acceptance items."]]),
        ("h1", "9. Schedule and Resources"),
        ("p", f"Evidence was collected on {EVIDENCE_DATE} using the installed local runtimes, local PostgreSQL database, and Chromium. The package is prepared for the {SUBMISSION_DEADLINE} {COURSE} submission. No production environment or billable provider request was required for the verified suite."),
        ("h1", "10. Validation Checklist and Test Reports"),
        ("bullets", ["Entry: source code is on the integrated branch, dependencies are installed, and test data/configuration is available without exposing secrets.", "Exit: automated suites complete without failures, result artifacts are retained, and unsupported requirements are clearly identified.", "A final course submission also requires human review of professor template alignment, cover metadata, and any instructor-specific signature/checklist requirements."]),
    ]
    detailed_case_data = [
        ("TC-001", "Health endpoint", "Backend dependencies installed; API test client available.", "GET /api/v1/health", ["Invoke the health endpoint.", "Assert the response status and health payload."], "A healthy API response is returned.", "Healthy response; backend suite passed.", "backend/tests/test_health.py"),
        ("TC-002", "Catalog list/detail", "Catalog fixture/session available.", "List request, valid component ID, missing component ID", ["Request the paged component list.", "Request a valid component detail.", "Request a missing component and verify the error."], "The list is paged, valid detail is returned, and missing detail returns 404.", "Paged records and expected 404 behavior; backend suite passed.", "backend/tests/test_catalog_api.py"),
        ("TC-003", "Compatibility rules", "Compatibility fixtures and component records loaded.", "Supported, incompatible, and incomplete component combinations", ["Submit known supported combinations.", "Submit intentionally incompatible combinations.", "Submit a combination with missing specifications.", "Inspect status, explanation, and affected IDs."], "Known cases are classified correctly, with explanations and affected IDs; incomplete data remains explicit.", "Known cases classified with details; backend suite passed.", "backend/tests/test_compatibility.py"),
        ("TC-004", "Recommendation constraints", "Recommendation fixtures and catalog records loaded.", "Budget, workload, storage, power, and preference request", ["Submit a constrained recommendation request.", "Allow the deterministic tool to filter and score candidates.", "Revalidate the returned component set.", "Inspect budget, workload, and compatibility details."], "A catalog-backed constrained recommendation is returned, or an infeasible request receives a safe result.", "Constrained recommendation returned or safe infeasible result; backend suite passed.", "backend/tests/test_recommendation.py; backend/tests/test_recommendation_tool.py"),
        ("TC-005", "Saved-build persistence", "Isolated test database/session; authenticated test subjects configured.", "Build payload, owner subject, revision, update/delete requests", ["Create a saved build.", "List and retrieve the owner’s build.", "Update using the current revision.", "Verify stale revision and wrong-owner access are rejected.", "Delete and verify removal."], "The owner can persist and update a build; stale revisions and wrong-owner access are rejected; deletion removes it.", "Persistence, revision, ownership, and delete behavior passed in isolated tests.", "backend/tests/test_saved_builds_api.py"),
        ("TC-006", "Token verification", "JWT verifier configured with test issuer/audience/key fixtures.", "Valid and invalid token variants", ["Submit a valid token.", "Submit issuer, audience, signature, expiry, and subject failures.", "Inspect HTTP authorization outcomes."], "A valid token is accepted and issuer, audience, signature, expiry, and subject failures are rejected.", "Valid token accepted; invalid variants rejected; backend suite passed.", "backend/tests/test_tokens.py"),
        ("TC-007", "Advisor success", "Advisor service configured with a deterministic fake Gemini response and recommendation runner.", "Natural-language prompt and structured recommend_build function call", ["Send a prompt to the Advisor service.", "Return exactly one allowed function call.", "Validate its arguments with Pydantic.", "Run deterministic recommendation and compatibility validation.", "Inspect the compatible Advisor envelope."], "Exactly one allowed call is validated, deterministic logic produces the build, and the compatible envelope is returned.", "Valid function-call arguments reached the deterministic runner and returned a compatible envelope.", "backend/tests/test_advisor.py"),
        ("TC-008", "Advisor provider timeout", "Advisor service configured with a provider exception fake.", "Prompt causing a simulated provider timeout/error", ["Invoke Advisor with the provider fake.", "Verify the provider exception is caught.", "Verify the deterministic runner is not called after provider failure.", "Inspect the safe unavailable response."], "The provider error is caught, no unvalidated build is produced, and status=unavailable is returned.", "Unavailable response returned without exposing provider details or producing an unvalidated build.", "backend/tests/test_advisor.py"),
        ("TC-009", "Advisor transient retry configuration", "google-genai types or test doubles available.", "Default client factory configuration", ["Construct the default client configuration.", "Inspect timeout and retry options.", "Verify 3 attempts and status codes 503/504.", "Verify bounded initial and maximum delays."], "The client uses a 20-second request timeout and three bounded attempts for 503/504 responses.", "Retry configuration matched the bounded 503/504 policy; backend suite passed.", "backend/tests/test_advisor.py"),
        ("TC-010", "Frontend data mapping", "Node dependencies installed; mapper tests available.", "Representative catalog, build, and Advisor API response objects", ["Map successful Advisor and catalog responses.", "Map unavailable/invalid response states.", "Verify missing data is not invented.", "Run the frontend test command."], "Successful and unavailable states map correctly without inventing missing data; frontend tests pass.", "Mappers and response-state handling passed; frontend suite passed.", "src/api/mappers.test.js; npm test"),
        ("TC-011", "Guided browser save/refresh/compare", "Playwright server configured; browser flow uses mocked account/API responses.", "Mocked sign-in, build payloads, saved-build responses", ["Complete the guided build flow.", "Save the build and verify the saved list.", "Refresh/reload the saved list.", "Open, edit, compare, and delete saved builds.", "Sign out."], "The mocked browser journey completes save, refresh, edit, compare, delete, and sign-out without failure.", "Mocked browser journey passed, including save, refresh, edit, compare, delete, and sign-out.", "e2e/frontend-flows.spec.js"),
        ("TC-012", "Signed-out safety", "Playwright server configured with no live credentials.", "Unauthenticated landing/auth navigation", ["Open the application signed out.", "Navigate to sign-in/create-account views.", "Attempt protected navigation without a session.", "Verify safe recovery and no private data exposure."], "Signed-out routes remain safe and recoverable without exposing private data.", "Signed-out safety journey passed.", "e2e/signed-out.spec.js"),
    ]
    detailed_case_blocks = [("h1", "4. Detailed Test Procedures")]
    for case_id, name, preconditions, inputs, steps, expected, actual, evidence in detailed_case_data:
        detailed_case_blocks.append(("h2", f"{case_id} - {name}"))
        detailed_case_blocks.append(("table", ["Field", "Value"], [["Preconditions", preconditions], ["Inputs", inputs], ["Actual result", actual], ["Evidence", evidence]]))
        detailed_case_blocks.append(("table", ["Step", "Procedure", "Expected outcome", "Actual result"], [[str(index), step, expected, actual if index == len(steps) else "Passed"] for index, step in enumerate(steps, 1)]))

    test_cases = [
        ("h1", "Document Control and Test Case Template Fields"),
        ("table", ["Template field", "SPECS value"], [["Test Case Name", "SPECS integrated automated and browser test cases"], ["Test Case ID", "TC-001 through TC-012"], ["Created By", TEAM_MEMBERS], ["Windows User", "Local development environment; no personal account value included"], ["Component", "Frontend, backend API, domain, persistence, authentication, and Advisor"], ["Creation / Modified Date", SUBMISSION_DEADLINE], ["Requirements Covered", "FR-01 through FR-23 and applicable NFR evidence"], ["Purpose of test", "Verify implementation-grounded behavior and preserve safe failure handling."], ["Input Test Data", "Catalog fixtures, isolated SQLite sessions, mocked account/API responses, and deterministic provider fakes."], ["Overall Outcome", "Documented cases passed where executed; live-provider and formal performance cases remain not tested."]]),
        ("h1", "1. Test Case Format"),
        ("p", "The following cases document existing automated coverage. They are not new manual claims; each case is tied to a named test suite or source-level assertion."),
        ("h1", "2. Test Steps and Expected Outcomes"),
        ("table", ["#", "Description", "Expected Outcome", "Actual Result", "Status"], [["1", "Run backend pytest suite.", "All backend tests pass.", "84 passed.", "Passed"], ["2", "Run frontend Node tests.", "All frontend tests pass.", "22 passed.", "Passed"], ["3", "Run mocked/signed-out Playwright suites.", "All safe browser journeys pass.", "10 passed.", "Passed"], ["4", "Inspect live provider requirements.", "No credentials or billable requests are used without approval.", "Not executed.", "Not Tested"], ["5", "Inspect performance/load criteria.", "No invented timing or availability claim is reported.", "Not executed.", "Not Tested"]]),
        ("h1", "3. Test Cases"),
        ("table", ["ID", "Scenario", "Expected result", "Evidence"], [["TC-001", "Health endpoint", "Returns healthy API response.", "backend/tests/test_health.py; backend suite passed"], ["TC-002", "Catalog list/detail", "Returns paged records and 404 for missing IDs.", "backend/tests/test_catalog_api.py"], ["TC-003", "Compatibility rules", "Known supported/incompatible/incomplete combinations are classified with details.", "backend/tests/test_compatibility.py"], ["TC-004", "Recommendation constraints", "Generated build respects budget/workload/storage and is revalidated.", "backend/tests/test_recommendation.py, test_recommendation_tool.py"], ["TC-005", "Saved build persistence", "Create/update/delete and ownership behavior use isolated test sessions.", "backend/tests/test_saved_builds_api.py"], ["TC-006", "Token verification", "Issuer/audience/signature/expiry/subject failures are rejected.", "backend/tests/test_tokens.py"], ["TC-007", "Advisor success", "Valid function-call arguments reach deterministic runner and return compatible envelope.", "backend/tests/test_advisor.py; passed"], ["TC-008", "Advisor provider timeout", "Timeout/provider exception returns unavailable and does not call optimizer.", "backend/tests/test_advisor.py; passed"], ["TC-009", "Advisor transient retry configuration", "Default client configures 3 attempts for 503/504 with bounded backoff.", "backend/tests/test_advisor.py; passed"], ["TC-010", "Frontend data mapping", "Advisor/catalog/build responses map without inventing missing data.", "src/api/*.test.js; 22 frontend tests passed"], ["TC-011", "Guided browser save/refresh/compare", "Mocked account flow saves, refreshes, edits, compares, deletes, and signs out.", "e2e/frontend-flows.spec.js; passed"], ["TC-012", "Signed-out safety", "Unauthenticated landing/auth flows remain safe and recoverable.", "e2e/signed-out.spec.js; passed"]]),
        *detailed_case_blocks,
        ("h1", "3. Unexecuted or Unverified Cases"),
        ("bullets", ["Live Supabase password-grant and cross-user isolation journeys were not run in this documentation pass.", "Live Gemini success/503/504 provider behavior was not exercised; tests use deterministic fakes and SDK option inspection.", "Load, availability, recovery, browser matrix, and user study criteria remain unverified."]),
    ]
    results = [
        ("h1", "1. Execution Summary"),
        ("table", ["Suite", "Date", "Result", "Scope"], [["Backend pytest", "2026-12-09", "PASS: 84 passed", "Backend unit/API/domain/persistence tests; DB isolated in tests."], ["Frontend Node tests", "2026-12-09", "PASS: 22 passed", "Mappers, state, navigation, metrics, and Advisor response mapping."], ["Playwright mocked/signed-out", "2026-12-09", "PASS: 10 passed", "Frontend flows, signed-out safety, mocked account/API journeys."], ["Live Supabase/Gemini E2E", "Not run", "NOT EXECUTED", "Credentials and external provider side effects intentionally excluded."]]),
        ("h1", "2. Manual Verification Evidence"),
        ("p", "The entries below are separated from automated results. They record only observations reported by the developer or explicitly identify missing evidence; they are not claims from the automated suites."),
        ("table", ["Manual scenario", "Evidence classification", "Observed/report status", "Remaining verification"], [["Live Supabase account creation and sign-in", "Developer-reported observation", "Authentication was reported as working normally; no live account transcript or credential is included.", "Human confirmation of account creation and sign-in is still required."], ["Authenticated build save, refresh, and reload", "Developer-reported API observation", "Saved-build APIs were reported as working normally; the package’s browser tests use mocked authentication/API responses.", "Confirm one live save, refresh, and reload with a real Supabase session."], ["Successful Gemini Advisor generation", "No successful live observation supplied", "The available provider evidence documents 504/unavailable handling and fake-provider tests; no live successful Gemini generation is claimed.", "Human must run one approved live Advisor request."], ["Cross-user private-build isolation", "Unverified", "Not run in the documentation pass; no automated result is substituted.", "Run an approved two-account test and retain redacted evidence if required."]]),
        ("h1", "3. Database Verification Evidence"),
        ("table", ["Check", "Observed result"], [["Effective target", "127.0.0.1:5432/specs_integration_dev"], ["Migration head", "20261124_05"], ["Tables", "alembic_version, components, users, builds, build_items"], ["Catalog", "132 components: 126 primary plus 6 supplemental coolers"], ["Pricing", "132 illustrative fixture prices; not live retailer pricing"], ["Initial saved state", "0 users, 0 builds, 0 build items at initialization verification"]]),
        ("h1", "4. Defects and Known Limitations"),
        ("bullets", ["Gemini provider 503/504 instability was addressed with bounded SDK retries; no live provider request was made in this documentation run.", "Live credentials/configuration are intentionally excluded from the package.", "Some source specifications are incomplete; compatibility results may be unknown/incomplete.", "The application is a local integration build, not a production deployment."]),
        ("h1", "5. Release Recommendation"),
        ("p", "The integrated application is suitable for instructor review of the implemented local workflows, provided the human reviewer confirms course metadata, signatures, and any portal-specific formatting. It is not evidence of the deferred production, performance, availability, recovery, or live-provider requirements."),
    ]
    release = [
        ("h1", "1. Release Identification"),
        ("table", ["Field", "Value"], [["Project", PROJECT_NAME], ["Team", TEAM_MEMBERS], ["Course", f"{COURSE}, {SEMESTER}"], ["Instructor", INSTRUCTOR], ["Release", f"{PROJECT_NAME} {DOCUMENT_VERSION}"], ["Submission deadline", SUBMISSION_DEADLINE], ["Branch", "codex/specs-final-integration"], ["Evidence date", EVIDENCE_DATE], ["Database", "Local specs_integration_dev only"], ["Catalog", "132 components with illustrative pricing"]]),
        ("h1", "2. Included Features"),
        ("bullets", ["Catalog browsing and component provenance display.", "Manual builder, generated recommendations, deterministic compatibility evaluation, replacement candidates, and compare workflow.", "Supabase-authenticated saved-build create/update/rename/duplicate/import/delete behavior.", "Gemini Advisor with constrained function calling, deterministic validation, safe unavailable response, and bounded transient 503/504 retries.", "Local PostgreSQL/Alembic setup and catalog import procedure."]),
        ("h1", "3. Fixes and Integration Work"),
        ("bullets", ["Authentication and persistence integration completed across frontend and backend.", "AI Advisor integration completed without allowing unvalidated model output to become a build.", "Importer allow-list expanded to include the disposable `specs_integration_dev` database.", "Advisor provider failures remain user-safe and no longer fail immediately on transient 503/504 responses." ]),
        ("h1", "4. Limitations and Deferred Work"),
        ("table", ["Area", "Status"], [["Live pricing", "Not implemented; prices are illustrative fixture values."], ["Admin tooling", "Deferred."], ["Public sharing", "Deferred."], ["Production deployment", "Not delivered or verified."], ["Performance/load/availability/recovery", "Unverified or deferred; no invented metrics."], ["Live provider E2E", "Requires human-supplied credentials and approval."], ["Template alignment", "Structural comparison completed; human review remains for course metadata, signatures, and portal formatting."]]),
        ("h1", "5. Team Contribution Record"),
        ("table", ["Team member", "Git-supported contribution evidence"], [["Evan Nguyen", "AI Advisor API/frontend integration, deterministic Advisor boundary, build workflow and catalog/recommendation integration."], ["Hong An Tran", "Supabase token verification, PostgreSQL/RLS and migration/import safety, test isolation, and Supabase setup documentation."]]),
        ("h1", "6. Upgrade and Rollback Notes"),
        ("p", "The local database can be initialized through the committed Alembic chain and importer. No database deletion or recreation is part of this release package. Any production migration, deployment, provider configuration, or key management remains outside this submission artifact."),
    ]
    checklist = [
        ("h1", "1. Professor Deliverable Checklist"),
        ("table", ["Submission metadata", "Final value"], [["Project", PROJECT_NAME], ["Team", TEAM_MEMBERS], ["Course", COURSE], ["Instructor", INSTRUCTOR], ["Semester", SEMESTER], ["Deadline", SUBMISSION_DEADLINE], ["Document version", DOCUMENT_VERSION], ["Approvals", "Unsigned; instructor/team signatures remain for human completion"]]),
        ("table", ["Required deliverable", "Provided artifact", "Status", "Human review"], [["Project Charter", "01_SPECS_Project_Charter.docx/.pdf", "Template-aligned draft", "Confirm course/student metadata and signatures."], ["Software Requirements Specification", "02_SPECS_Software_Requirements_Specification.docx/.pdf", "Template-aligned draft", "Confirm required cover/logo and final TOC fields."], ["Use-Case Specification", "03_SPECS_Use_Case_Specification.docx/.pdf", "Template-aligned draft", "Confirm required RUP/CxOne use-case numbering and diagram notation."], ["Software Design Specification", "04_SPECS_Software_Design_Specification.docx/.pdf", "Template-aligned draft", "Confirm instructor expects local rather than proposed deployment view."], ["Test Plan / RTM", "05_SPECS_Test_Plan_and_Traceability.docx/.pdf", "Template-aligned draft", "Confirm required CxOne QA sections and approval fields."], ["Test Cases", "06_SPECS_Test_Cases.docx/.pdf", "Template-aligned draft", "Confirm whether one separate document per case is required."], ["Test Results", "07_SPECS_Test_Results.docx/.pdf and Excel summaries", "Verified", "Attach any required screenshots or CI links."], ["Release Notes", "08_SPECS_Release_Notes.docx/.pdf", "Complete draft", "Confirm release naming convention."], ["Submission checklist", "09_SPECS_Submission_Checklist.docx/.pdf", "Complete draft", "Check portal file naming and upload rules."], ["Editable diagrams/assets", "assets/*.png", "Provided", "Confirm whether source diagram files are required."], ["Application source", "Repository branch", "Existing", "Submit separately if required by course portal."]]),
        ("h1", "2. Final Human Review Items"),
        ("numbers", ["Confirm the final documents against the supplied legacy DOC/DOTX/XLS/XLSX templates, including title metadata, revision history, cover/logo fields, and table numbering.", f"Confirm {TEAM_MEMBERS}, {COURSE}, {INSTRUCTOR}, {SEMESTER}, and the {SUBMISSION_DEADLINE} deadline are correct for the portal.", "Review every implemented/partial/deferred/unverified classification against the instructor’s rubric.", "Complete only the required team and instructor signatures; no approval has been fabricated.", "Decide whether to include the PDFs, editable DOCX files, Excel workbooks, and BUILD_AND_DEPLOYMENT.md.", "Do not include `.env`, passwords, API keys, provider tokens, private test credentials, or database connection strings.", "If live Supabase/Gemini evidence is required, obtain explicit approval and run it separately with redacted artifacts."]),
        ("h1", "3. Verified Environment Handoff"),
        ("p", "Backend launch: `& .\\backend\\.venv\\Scripts\\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`. Frontend launch: `npm run dev`. The local database target used for initialization was `127.0.0.1:5432/specs_integration_dev`."),
    ]
    specs = [
        ("01_SPECS_Project_Charter", "SPECS Project Charter", charter),
        ("02_SPECS_Software_Requirements_Specification", "SPECS Software Requirements Specification", srs),
        ("03_SPECS_Use_Case_Specification", "SPECS Use-Case Specification", use_cases),
        ("04_SPECS_Software_Design_Specification", "SPECS Software Design Specification", sds),
        ("05_SPECS_Test_Plan_and_Traceability", "SPECS Test Plan and Requirements Traceability", test_plan),
        ("06_SPECS_Test_Cases", "SPECS Test Case Specification", test_cases),
        ("07_SPECS_Test_Results", "SPECS Test Results", results),
        ("08_SPECS_Release_Notes", "SPECS Release Notes", release),
        ("09_SPECS_Submission_Checklist", "SPECS Final Submission Checklist", checklist),
    ]
    generated = []
    for filename, title, blocks in specs:
        generated.extend(render_document(filename, title, blocks, diagrams))
    readme = OUT / "README.md"
    readme.write_text(
        f"# {PROJECT_NAME} Final Submission Package\n\nPrepared for the {SUBMISSION_DEADLINE} deadline from the integrated `codex/specs-final-integration` branch.\n\n"
        f"Project: {PROJECT_NAME}\nTeam: {TEAM_MEMBERS}\nCourse: {COURSE}\nInstructor: {INSTRUCTOR}\nSemester: {SEMESTER}\nDocument version: {DOCUMENT_VERSION}\n\n"
        "The package contains editable DOCX files, matching PDF copies, Excel test-summary/report workbooks, PNG UML/ER/activity/use-case diagrams, and BUILD_AND_DEPLOYMENT.md. The supplied templates were compared structurally; legacy formats still require final human entry of metadata, signatures, and portal-specific formatting.\n\n"
        "Verified evidence: 84 backend tests passed, 22 frontend tests passed, and 10 safe mocked/signed-out Playwright tests passed. The local database `127.0.0.1:5432/specs_integration_dev` was verified at Alembic revision `20261124_05` with 132 components.\n\n"
        "Manual verification is reported separately: authentication and saved-build APIs were reported as working normally; live account creation, browser refresh persistence, successful live Gemini generation, and cross-user isolation remain human verification items unless explicitly evidenced.\n\n"
        "Do not add credentials, `.env` files, API keys, passwords, or private live-test credentials to this package.\n",
        encoding="utf-8",
    )
    print("Generated files:")
    for path in sorted(OUT.glob("*.docx")) + sorted(OUT.glob("*.pdf")) + [readme]:
        print(path)
    print("Assets:")
    for path in sorted(ASSETS.glob("*.png")):
        print(path)


if __name__ == "__main__":
    build_docs()
