from __future__ import annotations

import json
import os
import tempfile
import threading
import uuid
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse


PORT = 8000
BASE_DIR = Path(__file__).resolve().parent
LOGO_PATH = BASE_DIR / "logo.png"
LOCAL_RESERVATIONS_PATH = BASE_DIR / "reservations.json"
TMP_RESERVATIONS_PATH = Path(tempfile.gettempdir()) / "cs_room_checker_reservations.json"
RESERVATIONS_LOCK = threading.Lock()
IS_VERCEL = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))

TIME_SLOTS: list[tuple[str, str]] = [
    ("09:00", "10:30"),
    ("10:30", "12:00"),
    ("12:00", "13:30"),
    ("13:30", "15:00"),
    ("15:00", "16:30"),
    ("16:30", "18:00"),
    ("18:00", "19:30"),
    ("19:30", "21:00"),
]

DAYS_OF_WEEK: list[str] = [
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
]

FLOOR_LABELS: dict[str, str] = {
    "1": "Ground Floor (1xx)",
    "2": "First Floor (2xx)",
    "3": "Second Floor (3xx)",
}

# Known rooms and labs across Block C and Block S.
# Any new room code added in future timetables (e.g. BSE) is also auto-detected
# using its block prefix (C/S) and floor digit (1xx/2xx/3xx).
ROOM_CATALOG: dict[str, dict[str, object]] = {
    # Block C — Ground Floor (1xx)
    "C103": {"kind": "Lab", "label": "Computer LAB 06", "capacity": 50},
    "C104": {"kind": "Classroom", "label": "Classroom", "capacity": 52},
    "C105": {"kind": "Classroom", "label": "Classroom", "capacity": 102},
    "C106": {"kind": "Classroom", "label": "Classroom", "capacity": 50},
    "C107": {"kind": "Lab", "label": "Computer LAB 07", "capacity": 50},
    "C108": {"kind": "Classroom", "label": "Classroom", "capacity": 44},
    # Block C — First Floor (2xx)
    "C202": {"kind": "Classroom", "label": "Classroom", "capacity": 46},
    "C203": {"kind": "Classroom", "label": "Classroom", "capacity": 58},
    "C204": {"kind": "Classroom", "label": "Classroom", "capacity": 58},
    "C205": {"kind": "Classroom", "label": "Classroom", "capacity": 77},
    "C206": {"kind": "Lab", "label": "Physics Lab Dhamtor", "capacity": None},
    "C207": {"kind": "Lab", "label": "DLD & Microprocessor Lab", "capacity": None},
    "C208": {"kind": "Classroom", "label": "Classroom", "capacity": 50},
    "C210": {"kind": "Classroom", "label": "Classroom", "capacity": 50},
    "C211": {"kind": "Classroom", "label": "Classroom", "capacity": 40},
    # Block C — Second Floor (3xx)
    "C303": {"kind": "Lab", "label": "Computer LAB 08", "capacity": 50},
    "C304": {"kind": "Lab", "label": "Computer LAB 10", "capacity": 30},
    "C312": {"kind": "Lab", "label": "Computer LAB 09 (CISCO)", "capacity": 50},
    # Block S — Ground Floor (1xx)
    "S101": {"kind": "Classroom", "label": "Classroom", "capacity": 45},
    "S102": {"kind": "Lab", "label": "Computer LAB 02", "capacity": 40},
    "S103": {"kind": "Classroom", "label": "Classroom", "capacity": 52},
    "S104": {"kind": "Classroom", "label": "Classroom", "capacity": 106},
    "S105": {"kind": "Classroom", "label": "Classroom", "capacity": 52},
    "S107": {"kind": "Classroom", "label": "Classroom", "capacity": 45},
    "S108": {"kind": "Lab", "label": "Computer LAB 01", "capacity": 50},
    # Block S — First Floor (2xx)
    "S202": {"kind": "Classroom", "label": "Classroom", "capacity": 42},
    "S203": {"kind": "Classroom", "label": "Classroom", "capacity": 60},
    "S204": {"kind": "Classroom", "label": "Classroom", "capacity": 61},
    "S205": {"kind": "Classroom", "label": "Classroom", "capacity": 80},
    "S206": {"kind": "Classroom", "label": "Classroom", "capacity": 56},
    "S207": {"kind": "Classroom", "label": "Classroom", "capacity": 56},
    "S208": {"kind": "Lab", "label": "Computer LAB 11", "capacity": 30},
    "S211": {"kind": "Classroom", "label": "Classroom", "capacity": 40},
    # Block S — Second Floor (3xx)
    "S303": {"kind": "Lab", "label": "Computer LAB 04", "capacity": 50},
    "S304": {"kind": "Lab", "label": "Computer LAB 05", "capacity": 30},
    "S311": {"kind": "Classroom", "label": "Classroom", "capacity": 43},
    "S312": {"kind": "Lab", "label": "Computer LAB 03", "capacity": 50},
    "S313": {"kind": "Classroom", "label": "Classroom", "capacity": 40},
}

# Tuple schema:
#   (section, day, start_time, end_time, room_code, course, teacher, note)
TimetableEntry = tuple[str, str, str, str, str, str, str, str]

BCS_TIMETABLE: list[TimetableEntry] = [
    # BCS 1A (Page 5)
    ("BCS 1A", "Monday", "09:00", "10:30", "S206", "Applications of Information and Communication Technologies", "Dr. Ehzaz Mustafa", "01 Hr Class"),
    ("BCS 1A", "Monday", "10:30", "12:00", "C211", "Exploring Quantitative Skills", "Zahoor Muhammad", ""),
    ("BCS 1A", "Monday", "13:30", "15:00", "S105", "Discrete Structures", "Aisha", ""),
    ("BCS 1A", "Monday", "15:00", "16:30", "S105", "Functional English", "Rashid Ahmed Shah (VF)", ""),
    ("BCS 1A", "Tuesday", "12:00", "15:00", "C107", "Applications of Information and Communication Technologies", "Dr. Ehzaz Mustafa", ""),
    ("BCS 1A", "Tuesday", "15:00", "16:30", "C208", "Functional English", "Rashid Ahmed Shah (VF)", ""),
    ("BCS 1A", "Wednesday", "09:00", "10:30", "C203", "Applications of Information and Communication Technologies", "Dr. Ehzaz Mustafa", "01 Hr Class"),
    ("BCS 1A", "Wednesday", "10:30", "12:00", "C202", "Pre-Calculus I", "Dr. Saeed ur Rahman", ""),
    ("BCS 1A", "Wednesday", "13:30", "16:30", "C105", "Understanding of Holy Quran - I (Fehme-Quran-I)", "Dr. Riffat Shaheen (VF)", ""),
    ("BCS 1A", "Thursday", "09:00", "10:30", "C204", "Exploring Quantitative Skills", "Zahoor Muhammad", ""),
    ("BCS 1A", "Thursday", "10:30", "12:00", "C210", "Pre-Calculus I", "Dr. Saeed ur Rahman", ""),
    ("BCS 1A", "Friday", "09:00", "10:30", "C205", "Discrete Structures", "Aisha", ""),
    ("BCS 1A", "Friday", "10:30", "12:00", "C105", "Fundamentals of Psychology", "Saba Rehman (VF)", "01 Hr Class"),
    ("BCS 1A", "Friday", "12:00", "13:30", "C104", "Fundamentals of Psychology", "Saba Rehman (VF)", "01 Hr Class"),

    # BCS 1B (Page 6)
    ("BCS 1B", "Monday", "10:30", "12:00", "S101", "Discrete Structures", "Maryam Ali", ""),
    ("BCS 1B", "Monday", "12:00", "13:30", "C203", "Functional English", "Rashid Ahmed Shah (VF)", ""),
    ("BCS 1B", "Monday", "13:30", "16:30", "S303", "Applications of Information and Communication Technologies", "Dr. Ehzaz Mustafa", ""),
    ("BCS 1B", "Tuesday", "12:00", "13:30", "C205", "Exploring Quantitative Skills", "Zahoor Muhammad", ""),
    ("BCS 1B", "Tuesday", "13:30", "16:30", "C104", "Fundamentals of Psychology", "Jawahir Tabassum (VF)", "01 Hr Class"),
    ("BCS 1B", "Wednesday", "09:00", "10:30", "C210", "Pre-Calculus I", "Dr. Saeed ur Rahman", ""),
    ("BCS 1B", "Wednesday", "12:00", "13:30", "C105", "Discrete Structures", "Maryam Ali", ""),
    ("BCS 1B", "Wednesday", "13:30", "16:30", "C105", "Understanding of Holy Quran - I (Fehme-Quran-I)", "Dr. Riffat Shaheen (VF)", ""),
    ("BCS 1B", "Thursday", "09:00", "10:30", "S211", "Pre-Calculus I", "Dr. Saeed ur Rahman", ""),
    ("BCS 1B", "Thursday", "10:30", "12:00", "S107", "Exploring Quantitative Skills", "Zahoor Muhammad", ""),
    ("BCS 1B", "Thursday", "15:00", "16:30", "S101", "Functional English", "Rashid Ahmed Shah (VF)", ""),
    ("BCS 1B", "Friday", "12:00", "13:30", "C105", "Applications of Information and Communication Technologies", "Dr. Ehzaz Mustafa", "01 Hr Class"),
    ("BCS 1B", "Friday", "13:30", "15:00", "S205", "Applications of Information and Communication Technologies", "Dr. Ehzaz Mustafa", "01 Hr Class"),

    # BCS 1C (Page 7)
    ("BCS 1C", "Monday", "09:00", "10:30", "C104", "Exploring Quantitative Skills", "Dr. Saima Anis", ""),
    ("BCS 1C", "Monday", "12:00", "13:30", "S311", "Discrete Structures", "Ayesha Irshad", ""),
    ("BCS 1C", "Monday", "13:30", "15:00", "C104", "Functional English", "Sehrish Bibi (VF)", ""),
    ("BCS 1C", "Monday", "15:00", "16:30", "S206", "Applications of Information and Communication Technologies", "Waqar Khursheed", "01 Hr Class"),
    ("BCS 1C", "Tuesday", "09:00", "10:30", "S103", "Exploring Quantitative Skills", "Dr. Saima Anis", ""),
    ("BCS 1C", "Tuesday", "12:00", "13:30", "S313", "Functional English", "Sehrish Bibi (VF)", ""),
    ("BCS 1C", "Wednesday", "13:30", "16:30", "S104", "Understanding of Holy Quran - I (Fehme-Quran-I)", "Usman Waheed (VF)", ""),
    ("BCS 1C", "Thursday", "13:30", "15:00", "S202", "Fundamentals of Psychology", "Saba Rehman (VF)", "01 Hr Class"),
    ("BCS 1C", "Thursday", "15:00", "16:30", "C202", "Fundamentals of Psychology", "Saba Rehman (VF)", "01 Hr Class"),
    ("BCS 1C", "Friday", "09:00", "10:30", "S207", "Discrete Structures", "Ayesha Irshad", ""),
    ("BCS 1C", "Friday", "10:30", "12:00", "S207", "Applications of Information and Communication Technologies", "Waqar Khursheed", "01 Hr Class"),
    ("BCS 1C", "Friday", "13:30", "16:30", "S102", "Applications of Information and Communication Technologies", "Waqar Khursheed", ""),

    # BCS 1D (Page 8)
    ("BCS 1D", "Monday", "10:30", "12:00", "C104", "Exploring Quantitative Skills", "Dr. Saima Anis", ""),
    ("BCS 1D", "Monday", "12:00", "13:30", "C202", "Functional English", "Zahida Ismat (VF)", ""),
    ("BCS 1D", "Monday", "13:30", "15:00", "C202", "Fundamentals of Psychology", "Mina Shah (VF)", "01 Hr Class"),
    ("BCS 1D", "Monday", "15:00", "16:30", "C208", "Fundamentals of Psychology", "Mina Shah (VF)", "01 Hr Class"),
    ("BCS 1D", "Tuesday", "09:00", "10:30", "C205", "Discrete Structures", "Muhammad Ali Khan", ""),
    ("BCS 1D", "Tuesday", "10:30", "12:00", "C205", "Exploring Quantitative Skills", "Dr. Saima Anis", ""),
    ("BCS 1D", "Tuesday", "12:00", "13:30", "C202", "Applications of Information and Communication Technologies", "Fuzel Jamil", "01 Hr Class"),
    ("BCS 1D", "Tuesday", "15:00", "16:30", "C204", "Functional English", "Zahida Ismat (VF)", ""),
    ("BCS 1D", "Wednesday", "10:30", "12:00", "C108", "Applications of Information and Communication Technologies", "Fuzel Jamil", "01 Hr Class"),
    ("BCS 1D", "Wednesday", "13:30", "16:30", "S104", "Understanding of Holy Quran - I (Fehme-Quran-I)", "Usman Waheed (VF)", ""),
    ("BCS 1D", "Thursday", "12:00", "15:00", "C107", "Applications of Information and Communication Technologies", "Fuzel Jamil", ""),
    ("BCS 1D", "Friday", "09:00", "10:30", "C106", "Discrete Structures", "Muhammad Ali Khan", ""),

    # BCS 2A (Page 9)
    ("BCS 2A", "Monday", "09:00", "10:30", "C105", "Object Oriented Programming", "Dr. Abdul Nasir Khan", ""),
    ("BCS 2A", "Monday", "10:30", "12:00", "S206", "Discrete Structures", "Bushra Mushtaq", ""),
    ("BCS 2A", "Monday", "12:00", "13:30", "S205", "Pre-Calculus II", "Dr. Zakir Hussain", ""),
    ("BCS 2A", "Tuesday", "12:00", "13:30", "S205", "Pre-Calculus II", "Dr. Zakir Hussain", ""),
    ("BCS 2A", "Tuesday", "13:30", "15:00", "C208", "Technical and Business Writing", "Sehrish Bibi (VF)", ""),
    ("BCS 2A", "Wednesday", "09:00", "10:30", "C104", "Object Oriented Programming", "Dr. Abdul Nasir Khan", ""),
    ("BCS 2A", "Wednesday", "12:00", "13:30", "S105", "Technical and Business Writing", "Sehrish Bibi (VF)", ""),
    ("BCS 2A", "Wednesday", "13:30", "16:30", "C206", "Applied Physics", "Nayab Pervez", ""),
    ("BCS 2A", "Thursday", "10:30", "12:00", "C108", "Discrete Structures", "Bushra Mushtaq", ""),
    ("BCS 2A", "Thursday", "13:30", "16:30", "C303", "Object Oriented Programming", "Dr. Abdul Nasir Khan", ""),
    ("BCS 2A", "Friday", "09:00", "12:00", "C104", "Applied Physics", "Nayab Pervez", "01 Hr Class"),
    ("BCS 2A", "Friday", "13:30", "16:30", "C105", "Understanding of Holy Quran - I (Fehm-e-Quran-I)", "Dr. Riffat Shaheen (VF)", ""),

    # BCS 2B (Page 10)
    ("BCS 2B", "Monday", "10:30", "12:00", "S207", "Discrete Structures", "Aisha", ""),
    ("BCS 2B", "Monday", "13:30", "15:00", "S205", "Pre-Calculus II", "Dr. Zakir Hussain", ""),
    ("BCS 2B", "Tuesday", "09:00", "12:00", "C303", "Object Oriented Programming", "Dr. Abdul Nasir Khan", ""),
    ("BCS 2B", "Tuesday", "13:30", "15:00", "S205", "Pre-Calculus II", "Dr. Zakir Hussain", ""),
    ("BCS 2B", "Tuesday", "15:00", "16:30", "S205", "Technical and Business Writing", "Kashif jamil (VF)", ""),
    ("BCS 2B", "Wednesday", "09:00", "12:00", "C206", "Applied Physics", "Nayab Pervez", ""),
    ("BCS 2B", "Wednesday", "12:00", "13:30", "C208", "Object Oriented Programming", "Dr. Abdul Nasir Khan", ""),
    ("BCS 2B", "Wednesday", "15:00", "16:30", "C208", "Technical and Business Writing", "Kashif jamil (VF)", ""),
    ("BCS 2B", "Thursday", "12:00", "13:30", "S207", "Discrete Structures", "Aisha", ""),
    ("BCS 2B", "Thursday", "13:30", "15:00", "C210", "Applied Physics", "Nayab Pervez", "01 Hr Class"),
    ("BCS 2B", "Thursday", "15:00", "16:30", "C204", "Applied Physics", "Nayab Pervez", "01 Hr Class"),
    ("BCS 2B", "Friday", "10:30", "12:00", "S104", "Object Oriented Programming", "Dr. Abdul Nasir Khan", ""),
    ("BCS 2B", "Friday", "13:30", "16:30", "C105", "Understanding of Holy Quran - I (Fehm-e-Quran-I)", "Dr. Riffat Shaheen (VF)", ""),

    # BCS 2C (Page 11)
    ("BCS 2C", "Monday", "09:00", "12:00", "C206", "Applied Physics", "Saima Ali", ""),
    ("BCS 2C", "Tuesday", "09:00", "10:30", "S207", "Object Oriented Programming", "Dr. Waqas Jadoon", ""),
    ("BCS 2C", "Tuesday", "10:30", "12:00", "S211", "Discrete Structures", "Muhammad Yasir", ""),
    ("BCS 2C", "Tuesday", "15:00", "16:30", "C106", "Technical and Business Writing", "Zainab Gul (VF)", ""),
    ("BCS 2C", "Wednesday", "09:00", "10:30", "C108", "Object Oriented Programming", "Dr. Waqas Jadoon", ""),
    ("BCS 2C", "Wednesday", "12:00", "13:30", "S103", "Technical and Business Writing", "Zainab Gul (VF)", ""),
    ("BCS 2C", "Thursday", "10:30", "12:00", "C211", "Discrete Structures", "Muhammad Yasir", ""),
    ("BCS 2C", "Thursday", "13:30", "16:30", "C104", "Applied Physics", "Saima Ali", "01 Hr Class"),
    ("BCS 2C", "Friday", "09:00", "12:00", "S304", "Object Oriented Programming", "Dr. Waqas Jadoon", ""),
    ("BCS 2C", "Friday", "13:30", "16:30", "S104", "Understanding of Holy Quran - I (Fehm-e-Quran-I)", "Dr. Muhammad Naeem Saddique (VF)", ""),

    # BCS 2R (Page 12)
    ("BCS 2R", "Monday", "16:30", "18:00", "S203", "Multivariable Calculus", "Dr. Muhammad Ayub", ""),
    ("BCS 2R", "Tuesday", "16:30", "18:00", "S207", "Multivariable Calculus", "Dr. Muhammad Ayub", ""),
    ("BCS 2R", "Wednesday", "16:30", "18:00", "S206", "Calculus and Analytic Geometry", "Dr. Zakir Hussain", ""),
    ("BCS 2R", "Thursday", "16:30", "18:00", "S204", "Calculus and Analytic Geometry", "Dr. Zakir Hussain", ""),

    # BCS 3A (Page 13)
    ("BCS 3A", "Monday", "09:00", "10:30", "C208", "Data Structures", "Muhammad Tariq", ""),
    ("BCS 3A", "Monday", "10:30", "12:00", "C105", "Calculus and Analytic Geometry", "Shumaila Irum", ""),
    ("BCS 3A", "Monday", "12:00", "15:00", "S312", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BCS 3A", "Tuesday", "09:00", "10:30", "C208", "Data Structures", "Muhammad Tariq", ""),
    ("BCS 3A", "Tuesday", "10:30", "12:00", "C208", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BCS 3A", "Tuesday", "12:00", "13:30", "C106", "Software Engineering", "Faiza Hameed", ""),
    ("BCS 3A", "Wednesday", "09:00", "10:30", "C204", "Software Engineering", "Faiza Hameed", ""),
    ("BCS 3A", "Wednesday", "10:30", "12:00", "C205", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BCS 3A", "Wednesday", "12:00", "13:30", "C205", "Calculus and Analytic Geometry", "Shumaila Irum", ""),
    ("BCS 3A", "Wednesday", "13:30", "16:30", "S311", "Fundamentals of Digital Logic Design", "Khurram Jahangir", "01 Hr Class"),
    ("BCS 3A", "Thursday", "09:00", "12:00", "C207", "Fundamentals of Digital Logic Design", "Khurram Jahangir", ""),
    ("BCS 3A", "Thursday", "13:30", "16:30", "C105", "Understanding of Holy Quran - II (Fehm-e-Quran-II)", "Dr. Muhammad Naeem Saddique (VF)", ""),
    ("BCS 3A", "Friday", "09:00", "12:00", "C312", "Data Structures", "Muhammad Tariq", ""),

    # BCS 3B (Page 14)
    ("BCS 3B", "Monday", "09:00", "10:30", "S204", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BCS 3B", "Monday", "12:00", "13:30", "S204", "Calculus and Analytic Geometry", "Shumaila Irum", ""),
    ("BCS 3B", "Monday", "13:30", "16:30", "C105", "Understanding of Holy Quran - II (Fehm-e-Quran-II)", "Asma Abdul Hameed (VF)", ""),
    ("BCS 3B", "Tuesday", "10:30", "12:00", "C105", "Software Engineering", "Syed Shahab Zarin", ""),
    ("BCS 3B", "Tuesday", "12:00", "13:30", "C208", "Data Structures", "Muhammad Tariq", ""),
    ("BCS 3B", "Tuesday", "13:30", "16:30", "S303", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BCS 3B", "Wednesday", "09:00", "10:30", "S203", "Data Structures", "Muhammad Tariq", ""),
    ("BCS 3B", "Wednesday", "10:30", "13:30", "C207", "Fundamentals of Digital Logic Design", "Khurram Jahangir", ""),
    ("BCS 3B", "Thursday", "09:00", "12:00", "C103", "Data Structures", "Muhammad Tariq", ""),
    ("BCS 3B", "Thursday", "12:00", "13:30", "S103", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BCS 3B", "Thursday", "13:30", "16:30", "S204", "Fundamentals of Digital Logic Design", "Khurram Jahangir", "01 Hr Class"),
    ("BCS 3B", "Friday", "09:00", "10:30", "S105", "Software Engineering", "Syed Shahab Zarin", ""),
    ("BCS 3B", "Friday", "10:30", "12:00", "C205", "Calculus and Analytic Geometry", "Shumaila Irum", ""),

    # BCS 3C (Page 15)
    ("BCS 3C", "Monday", "09:00", "10:30", "C203", "Fundamentals of Digital Logic Design", "Naseer Khan", "01 Hr Class"),
    ("BCS 3C", "Monday", "10:30", "12:00", "S202", "Fundamentals of Digital Logic Design", "Naseer Khan", "01 Hr Class"),
    ("BCS 3C", "Monday", "12:00", "13:30", "S207", "Database Systems", "Mehwish Sabir", ""),
    ("BCS 3C", "Monday", "13:30", "16:30", "C105", "Understanding of Holy Quran - II (Fehm-e-Quran-II)", "Asma Abdul Hameed (VF)", ""),
    ("BCS 3C", "Tuesday", "09:00", "10:30", "S104", "Data Structures", "Qurat Ul Ain", ""),
    ("BCS 3C", "Tuesday", "10:30", "12:00", "S206", "Database Systems", "Mehwish Sabir", ""),
    ("BCS 3C", "Wednesday", "09:00", "12:00", "S312", "Database Systems", "Mehwish Sabir", ""),
    ("BCS 3C", "Wednesday", "13:30", "15:00", "S205", "Calculus and Analytic Geometry", "Dr. Anwar Zeb", ""),
    ("BCS 3C", "Wednesday", "15:00", "16:30", "S205", "Software Engineering", "Iqra Sarfraz", ""),
    ("BCS 3C", "Thursday", "09:00", "10:30", "S204", "Software Engineering", "Iqra Sarfraz", ""),
    ("BCS 3C", "Thursday", "10:30", "12:00", "S204", "Calculus and Analytic Geometry", "Dr. Anwar Zeb", ""),
    ("BCS 3C", "Thursday", "13:30", "15:00", "C203", "Data Structures", "Qurat Ul Ain", ""),
    ("BCS 3C", "Friday", "09:00", "12:00", "C207", "Fundamentals of Digital Logic Design", "Naseer Khan", ""),
    ("BCS 3C", "Friday", "12:00", "15:00", "S312", "Data Structures", "Qurat Ul Ain", ""),

    # BCS 3R (Page 16)
    ("BCS 3R", "Tuesday", "16:30", "18:00", "S101", "Programming Fundamentals", "Malik Adnan Jaleel", ""),
    ("BCS 3R", "Wednesday", "16:30", "18:00", "S208", "Programming Fundamentals", "Malik Adnan Jaleel", ""),
    ("BCS 3R", "Thursday", "16:30", "18:00", "S312", "Programming Fundamentals", "Malik Adnan Jaleel", ""),
    ("BCS 3R", "Friday", "16:30", "18:00", "S104", "Programming Fundamentals", "Malik Adnan Jaleel", ""),

    # BCS 4A (Page 17)
    ("BCS 4A", "Monday", "10:30", "12:00", "C204", "Multivariable Calculus", "Dr. Abdul Sami Awan", ""),
    ("BCS 4A", "Monday", "12:00", "15:00", "C208", "Computer Networks", "Dr. Sardar Khaliq uz Zaman", "01 Hr Class"),
    ("BCS 4A", "Tuesday", "09:00", "12:00", "C312", "Computer Networks", "Dr. Sardar Khaliq uz Zaman", ""),
    ("BCS 4A", "Tuesday", "12:00", "13:30", "S204", "Information Security", "Dr. Farman Ullah", "01 Hr Class"),
    ("BCS 4A", "Tuesday", "13:30", "15:00", "S206", "Multivariable Calculus", "Dr. Abdul Sami Awan", ""),
    ("BCS 4A", "Tuesday", "15:00", "16:30", "C108", "Professional Practices", "Aniqa Zaman (engineer)", "01 Hr Class"),
    ("BCS 4A", "Wednesday", "09:00", "12:00", "S303", "Artificial Intelligence", "Zaib Un Nisa", ""),
    ("BCS 4A", "Wednesday", "13:30", "15:00", "C210", "Information Security", "Dr. Farman Ullah", "01 Hr Class"),
    ("BCS 4A", "Wednesday", "15:00", "16:30", "S202", "Professional Practices", "Aniqa Zaman (engineer)", "01 Hr Class"),
    ("BCS 4A", "Thursday", "10:30", "12:00", "S311", "Artificial Intelligence", "Zaib Un Nisa", "01 Hr Class"),
    ("BCS 4A", "Thursday", "13:30", "16:30", "S108", "Information Security", "Dr. Farman Ullah", ""),
    ("BCS 4A", "Friday", "10:30", "12:00", "S105", "Artificial Intelligence", "Zaib Un Nisa", "01 Hr Class"),

    # BCS 4B (Page 18)
    ("BCS 4B", "Monday", "09:00", "10:30", "S207", "Multivariable Calculus", "Dr. Abdul Sami Awan", ""),
    ("BCS 4B", "Monday", "10:30", "12:00", "S211", "Information Security", "Ahsan Khan", "01 Hr Class"),
    ("BCS 4B", "Tuesday", "09:00", "10:30", "C204", "Multivariable Calculus", "Dr. Abdul Sami Awan", ""),
    ("BCS 4B", "Tuesday", "10:30", "12:00", "C204", "Information Security", "Ahsan Khan", "01 Hr Class"),
    ("BCS 4B", "Tuesday", "13:30", "16:30", "C312", "Computer Networks", "Dr. Javid Ali", ""),
    ("BCS 4B", "Wednesday", "09:00", "10:30", "S103", "Artificial Intelligence", "Aisha", "01 Hr Class"),
    ("BCS 4B", "Wednesday", "10:30", "12:00", "S103", "Computer Networks", "Dr. Javid Ali", "01 Hr Class"),
    ("BCS 4B", "Wednesday", "12:00", "13:30", "S102", "Computer Networks", "Dr. Javid Ali", ""),
    ("BCS 4B", "Wednesday", "13:30", "16:30", "C303", "Information Security", "Ahsan Khan", ""),
    ("BCS 4B", "Thursday", "09:00", "12:00", "C208", "Professional Practices", "Aniqa Zaman (engineer)", "01 Hr Class"),
    ("BCS 4B", "Thursday", "13:30", "15:00", "C205", "Artificial Intelligence", "Aisha", "01 Hr Class"),
    ("BCS 4B", "Friday", "13:30", "16:30", "C103", "Artificial Intelligence", "Aisha", ""),

    # BCS 4C (Page 19)
    ("BCS 4C", "Monday", "12:00", "13:30", "C205", "Computer Networks", "Muhammad Yasir", "01 Hr Class"),
    ("BCS 4C", "Monday", "13:30", "15:00", "C204", "Information Security", "Ahsan Khan", "01 Hr Class"),
    ("BCS 4C", "Tuesday", "09:00", "12:00", "S313", "Professional Practices", "Aniqa Zaman (engineer)", "01 Hr Class"),
    ("BCS 4C", "Tuesday", "13:30", "15:00", "C210", "Artificial Intelligence", "Syed Shahab Zarin", "01 Hr Class"),
    ("BCS 4C", "Tuesday", "15:00", "16:30", "S211", "Artificial Intelligence", "Syed Shahab Zarin", "01 Hr Class"),
    ("BCS 4C", "Wednesday", "09:00", "12:00", "C304", "Computer Networks", "Muhammad Yasir", ""),
    ("BCS 4C", "Wednesday", "12:00", "13:30", "C312", "Artificial Intelligence", "Syed Shahab Zarin", ""),
    ("BCS 4C", "Wednesday", "13:30", "15:00", "C304", "Artificial Intelligence", "Syed Shahab Zarin", ""),
    ("BCS 4C", "Wednesday", "15:00", "16:30", "S204", "Multivariable Calculus", "Dr. Saeed ur Rahman", ""),
    ("BCS 4C", "Thursday", "12:00", "13:30", "C208", "Information Security", "Ahsan Khan", "01 Hr Class"),
    ("BCS 4C", "Thursday", "13:30", "15:00", "C108", "Multivariable Calculus", "Dr. Saeed ur Rahman", ""),
    ("BCS 4C", "Friday", "09:00", "12:00", "C304", "Information Security", "Ahsan Khan", ""),
    ("BCS 4C", "Friday", "13:30", "15:00", "C108", "Computer Networks", "Muhammad Yasir", "01 Hr Class"),

    # BCS 4R (Page 20)
    ("BCS 4R", "Monday", "16:30", "18:00", "S207", "Data Structures", "Waqar Khursheed", ""),
    ("BCS 4R", "Wednesday", "16:30", "18:00", "S312", "Data Structures", "Waqar Khursheed", ""),
    ("BCS 4R", "Friday", "12:00", "13:30", "S206", "Data Structures", "Waqar Khursheed", ""),
    ("BCS 4R", "Friday", "16:30", "18:00", "S312", "Data Structures", "Waqar Khursheed", ""),

    # BCS 5A (Page 21)
    ("BCS 5A", "Monday", "10:30", "12:00", "C205", "Software Requirement Engineering", "Ayesha Bibi", ""),
    ("BCS 5A", "Monday", "13:30", "15:00", "S104", "Advanced Programming", "Laiba Noor", "01 Hr Class"),
    ("BCS 5A", "Monday", "15:00", "16:30", "S104", "Multivariable Calculus", "Dr. Saeed Ullah Jan", ""),
    ("BCS 5A", "Tuesday", "09:00", "12:00", "S303", "Information Security", "Maryam Ali", ""),
    ("BCS 5A", "Tuesday", "13:30", "15:00", "C203", "Multivariable Calculus", "Dr. Saeed Ullah Jan", ""),
    ("BCS 5A", "Tuesday", "15:00", "16:30", "S101", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", "01 Hr Class"),
    ("BCS 5A", "Wednesday", "09:00", "10:30", "S204", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", "01 Hr Class"),
    ("BCS 5A", "Wednesday", "10:30", "12:00", "C211", "Theory of Automata", "Faryal Jahangir", ""),
    ("BCS 5A", "Wednesday", "12:00", "15:00", "C107", "Advanced Programming", "Laiba Noor", ""),
    ("BCS 5A", "Thursday", "09:00", "12:00", "C304", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", ""),
    ("BCS 5A", "Thursday", "12:00", "13:30", "C204", "Information Security", "Maryam Ali", "01 Hr Class"),
    ("BCS 5A", "Friday", "09:00", "10:30", "C210", "Theory of Automata", "Faryal Jahangir", ""),
    ("BCS 5A", "Friday", "10:30", "12:00", "C210", "Information Security", "Maryam Ali", "01 Hr Class"),
    ("BCS 5A", "Friday", "13:30", "15:00", "C208", "Advanced Programming", "Laiba Noor", "01 Hr Class"),
    ("BCS 5A", "Friday", "15:00", "16:30", "C208", "Software Requirement Engineering", "Ayesha Bibi", ""),

    # BCS 5B (Page 22)
    ("BCS 5B", "Monday", "09:00", "10:30", "S104", "Theory of Automata", "Faryal Jahangir", ""),
    ("BCS 5B", "Monday", "10:30", "12:00", "S104", "Software Requirement Engineering", "Sadaf Riaz", ""),
    ("BCS 5B", "Monday", "12:00", "13:30", "C204", "Multivariable Calculus", "Dr. Saeed Ullah Jan", ""),
    ("BCS 5B", "Monday", "15:00", "16:30", "C204", "Advanced Programming", "Nida Shafique", "01 Hr Class"),
    ("BCS 5B", "Tuesday", "09:00", "10:30", "S204", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", "01 Hr Class"),
    ("BCS 5B", "Tuesday", "10:30", "12:00", "S204", "Multivariable Calculus", "Dr. Saeed Ullah Jan", ""),
    ("BCS 5B", "Tuesday", "13:30", "16:30", "C303", "Information Security", "Maryam Ali", ""),
    ("BCS 5B", "Wednesday", "10:30", "12:00", "C210", "Information Security", "Maryam Ali", "01 Hr Class"),
    ("BCS 5B", "Wednesday", "12:00", "13:30", "C210", "Advanced Programming", "Nida Shafique", "01 Hr Class"),
    ("BCS 5B", "Wednesday", "13:30", "16:30", "S303", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", ""),
    ("BCS 5B", "Thursday", "10:30", "12:00", "S105", "Information Security", "Maryam Ali", "01 Hr Class"),
    ("BCS 5B", "Thursday", "13:30", "15:00", "C106", "Theory of Automata", "Faryal Jahangir", ""),
    ("BCS 5B", "Thursday", "15:00", "16:30", "S203", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", "01 Hr Class"),
    ("BCS 5B", "Friday", "10:30", "12:00", "S204", "Software Requirement Engineering", "Sadaf Riaz", ""),
    ("BCS 5B", "Friday", "13:30", "16:30", "C107", "Advanced Programming", "Nida Shafique", ""),

    # BCS 5C (Page 23)
    ("BCS 5C", "Monday", "09:00", "12:00", "C107", "Advanced Programming", "Nida Shafique", ""),
    ("BCS 5C", "Monday", "13:30", "15:00", "C210", "Software Requirement Engineering", "Sadaf Riaz", ""),
    ("BCS 5C", "Tuesday", "09:00", "10:30", "C104", "Advanced Programming", "Nida Shafique", "01 Hr Class"),
    ("BCS 5C", "Tuesday", "10:30", "12:00", "S311", "Information Security", "Yasar Khan", "01 Hr Class"),
    ("BCS 5C", "Tuesday", "13:30", "15:00", "S101", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", "01 Hr Class"),
    ("BCS 5C", "Tuesday", "15:00", "16:30", "S202", "Theory of Automata", "Muniba Firdous", ""),
    ("BCS 5C", "Wednesday", "09:00", "10:30", "S105", "Advanced Programming", "Nida Shafique", "01 Hr Class"),
    ("BCS 5C", "Wednesday", "12:00", "13:30", "S202", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", "01 Hr Class"),
    ("BCS 5C", "Wednesday", "15:00", "16:30", "S204", "Multivariable Calculus", "Dr. Saeed ur Rahman", ""),
    ("BCS 5C", "Thursday", "09:00", "10:30", "S207", "Information Security", "Yasar Khan", "01 Hr Class"),
    ("BCS 5C", "Thursday", "12:00", "13:30", "C108", "Software Requirement Engineering", "Sadaf Riaz", ""),
    ("BCS 5C", "Thursday", "13:30", "15:00", "C108", "Multivariable Calculus", "Dr. Saeed ur Rahman", ""),
    ("BCS 5C", "Thursday", "15:00", "16:30", "C108", "Theory of Automata", "Muniba Firdous", ""),
    ("BCS 5C", "Friday", "09:00", "12:00", "S208", "Information Security", "Yasar Khan", ""),
    ("BCS 5C", "Friday", "13:30", "16:30", "C304", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", ""),

    # BCS 5R (Page 24)
    ("BCS 5R", "Tuesday", "16:30", "18:00", "S204", "Theory of Automata", "Laiba Noor", ""),
    ("BCS 5R", "Wednesday", "16:30", "18:00", "S205", "Theory of Automata", "Laiba Noor", ""),
    ("BCS 5R", "Thursday", "16:30", "18:00", "S202", "Statistics and Probability Theory", "Muhammad Asif Rafique", ""),
    ("BCS 5R", "Friday", "16:30", "18:00", "S107", "Statistics and Probability Theory", "Muhammad Asif Rafique", ""),

    # BCS 6A (Page 25)
    ("BCS 6A", "Monday", "10:30", "12:00", "S311", "Design and Analysis of Algorithms", "Qurat Ul Ain", ""),
    ("BCS 6A", "Monday", "13:30", "15:00", "C203", "Mobile Application Development", "Dr. Jawad Khan", "01 Hr Class"),
    ("BCS 6A", "Monday", "15:00", "16:30", "C106", "Linear Algebra", "Zahoor Muhammad", ""),
    ("BCS 6A", "Tuesday", "09:00", "10:30", "S203", "HCI and Computer Graphics", "Faiza Hameed", "01 Hr Class"),
    ("BCS 6A", "Tuesday", "10:30", "12:00", "S203", "Linear Algebra", "Zahoor Muhammad", ""),
    ("BCS 6A", "Tuesday", "12:00", "13:30", "S107", "Machine Learning Fundamentals", "Dr. Ahmad Khan", "01 Hr Class"),
    ("BCS 6A", "Tuesday", "13:30", "16:30", "S107", "Introduction to Computer Architecture", "Muhammad Aftab", "01 Hr Class"),
    ("BCS 6A", "Wednesday", "09:00", "10:30", "C202", "Machine Learning Fundamentals", "Dr. Ahmad Khan", "01 Hr Class"),
    ("BCS 6A", "Wednesday", "10:30", "12:00", "S206", "Mobile Application Development", "Dr. Jawad Khan", "01 Hr Class"),
    ("BCS 6A", "Wednesday", "13:30", "15:00", "S206", "Design and Analysis of Algorithms", "Qurat Ul Ain", ""),
    ("BCS 6A", "Wednesday", "15:00", "16:30", "S206", "HCI and Computer Graphics", "Faiza Hameed", "01 Hr Class"),
    ("BCS 6A", "Thursday", "09:00", "12:00", "S102", "Introduction to Computer Architecture", "Muhammad Aftab", ""),
    ("BCS 6A", "Thursday", "13:30", "16:30", "S208", "Machine Learning Fundamentals", "Dr. Ahmad Khan", ""),
    ("BCS 6A", "Friday", "09:00", "12:00", "S108", "HCI and Computer Graphics", "Faiza Hameed", ""),
    ("BCS 6A", "Friday", "13:30", "16:30", "S208", "Mobile Application Development", "Dr. Jawad Khan", ""),

    # BCS 6B (Page 26)
    ("BCS 6B", "Monday", "09:00", "10:30", "S103", "Linear Algebra", "Muhammad Zubair", ""),
    ("BCS 6B", "Monday", "10:30", "12:00", "C203", "Machine Learning Fundamentals", "Dr. Ahmad Khan", "01 Hr Class"),
    ("BCS 6B", "Monday", "13:30", "15:00", "S206", "HCI and Computer Graphics", "Syed Shahab Zarin", "01 Hr Class"),
    ("BCS 6B", "Monday", "15:00", "16:30", "C104", "Mobile Application Development", "Dr. Jawad Khan", "01 Hr Class"),
    ("BCS 6B", "Tuesday", "10:30", "12:00", "S104", "Design and Analysis of Algorithms", "Qurat Ul Ain", ""),
    ("BCS 6B", "Tuesday", "13:30", "16:30", "C205", "Introduction to Computer Architecture", "Dr. Noman Ullah", "01 Hr Class"),
    ("BCS 6B", "Wednesday", "10:30", "12:00", "S104", "Design and Analysis of Algorithms", "Qurat Ul Ain", ""),
    ("BCS 6B", "Wednesday", "12:00", "13:30", "C203", "Machine Learning Fundamentals", "Dr. Ahmad Khan", "01 Hr Class"),
    ("BCS 6B", "Wednesday", "13:30", "16:30", "S312", "Mobile Application Development", "Dr. Jawad Khan", ""),
    ("BCS 6B", "Thursday", "09:00", "12:00", "S108", "Introduction to Computer Architecture", "Dr. Noman Ullah", ""),
    ("BCS 6B", "Thursday", "12:00", "13:30", "C205", "HCI and Computer Graphics", "Syed Shahab Zarin", "01 Hr Class"),
    ("BCS 6B", "Thursday", "13:30", "15:00", "C204", "Mobile Application Development", "Dr. Jawad Khan", "01 Hr Class"),
    ("BCS 6B", "Thursday", "15:00", "16:30", "S104", "Linear Algebra", "Muhammad Zubair", ""),
    ("BCS 6B", "Friday", "09:00", "12:00", "S303", "Machine Learning Fundamentals", "Dr. Ahmad Khan", ""),
    ("BCS 6B", "Friday", "13:30", "16:30", "S108", "HCI and Computer Graphics", "Syed Shahab Zarin", ""),

    # BCS 6C (Page 27)
    ("BCS 6C", "Monday", "09:00", "12:00", "S108", "HCI and Computer Graphics", "Faiza Hameed", ""),
    ("BCS 6C", "Monday", "12:00", "13:30", "C105", "Linear Algebra", "Muhammad Zubair", ""),
    ("BCS 6C", "Monday", "15:00", "16:30", "C203", "Machine Learning Fundamentals", "Dr. Nuhman Ul Haq", "01 Hr Class"),
    ("BCS 6C", "Tuesday", "12:00", "13:30", "C105", "Linear Algebra", "Muhammad Zubair", ""),
    ("BCS 6C", "Tuesday", "13:30", "16:30", "S312", "Machine Learning Fundamentals", "Dr. Nuhman Ul Haq", ""),
    ("BCS 6C", "Wednesday", "10:30", "12:00", "C105", "Design and Analysis of Algorithms", "Yasar Khan", ""),
    ("BCS 6C", "Wednesday", "12:00", "13:30", "C104", "Machine Learning Fundamentals", "Dr. Nuhman Ul Haq", "01 Hr Class"),
    ("BCS 6C", "Wednesday", "13:30", "15:00", "C205", "HCI and Computer Graphics", "Faiza Hameed", "01 Hr Class"),
    ("BCS 6C", "Wednesday", "15:00", "16:30", "C204", "Mobile Application Development", "Ayesha Bibi", "01 Hr Class"),
    ("BCS 6C", "Thursday", "09:00", "10:30", "C205", "Mobile Application Development", "Ayesha Bibi", "01 Hr Class"),
    ("BCS 6C", "Thursday", "10:30", "12:00", "C105", "Design and Analysis of Algorithms", "Yasar Khan", ""),
    ("BCS 6C", "Thursday", "12:00", "13:30", "C203", "HCI and Computer Graphics", "Faiza Hameed", "01 Hr Class"),
    ("BCS 6C", "Thursday", "13:30", "15:00", "C202", "Introduction to Computer Architecture", "Dr. Noman Ullah", "01 Hr Class"),
    ("BCS 6C", "Thursday", "15:00", "16:30", "C205", "Introduction to Computer Architecture", "Dr. Noman Ullah", "01 Hr Class"),
    ("BCS 6C", "Friday", "09:00", "12:00", "C303", "Mobile Application Development", "Ayesha Bibi", ""),
    ("BCS 6C", "Friday", "13:30", "16:30", "C303", "Introduction to Computer Architecture", "Dr. Noman Ullah", ""),

    # BCS 6R (Page 28)
    ("BCS 6R", "Monday", "16:30", "18:00", "S206", "Web Technologies", "Sadaf Riaz", "01 Hr Class"),
    ("BCS 6R", "Tuesday", "16:30", "18:00", "S102", "Web Technologies", "Sadaf Riaz", ""),
    ("BCS 6R", "Thursday", "16:30", "18:00", "S203", "Web Technologies", "Sadaf Riaz", "01 Hr Class"),
    ("BCS 6R", "Friday", "16:30", "18:00", "S303", "Web Technologies", "Sadaf Riaz", ""),

    # BCS 7A (Page 29)
    ("BCS 7A", "Monday", "09:00", "10:30", "C108", "DevOps for Cloud Computing", "Ahmed Ali", "01 Hr Class"),
    ("BCS 7A", "Monday", "10:30", "12:00", "C108", "Compiler Construction", "Faryal Jahangir", "01 Hr Class"),
    ("BCS 7A", "Monday", "12:00", "13:30", "C108", "Data Science Fundamentals", "Dr. Fiaz Gul Khan", "01 Hr Class"),
    ("BCS 7A", "Monday", "13:30", "15:00", "C108", "Advance Database Systems", "Nighat Usman", "01 Hr Class"),
    ("BCS 7A", "Monday", "15:00", "16:30", "C107", "DevOps for Cloud Computing", "Ahmed Ali", ""),
    ("BCS 7A", "Tuesday", "09:00", "12:00", "S102", "Advance Database Systems", "Nighat Usman", ""),
    ("BCS 7A", "Tuesday", "12:00", "13:30", "C211", "Compiler Construction", "Faryal Jahangir", "01 Hr Class"),
    ("BCS 7A", "Tuesday", "13:30", "15:00", "C211", "Data Science Fundamentals", "Dr. Fiaz Gul Khan", "01 Hr Class"),
    ("BCS 7A", "Tuesday", "15:00", "16:30", "C202", "DevOps for Cloud Computing", "Ahmed Ali", "01 Hr Class"),
    ("BCS 7A", "Wednesday", "09:00", "12:00", "S304", "Data Science Fundamentals", "Dr. Fiaz Gul Khan", ""),
    ("BCS 7A", "Wednesday", "13:30", "15:00", "S105", "Statistics and Probability Theory", "Dr. Shaista Jawad", ""),
    ("BCS 7A", "Thursday", "09:00", "12:00", "C303", "Compiler Construction", "Faryal Jahangir", ""),
    ("BCS 7A", "Thursday", "12:00", "13:30", "C303", "DevOps for Cloud Computing", "Ahmed Ali", ""),
    ("BCS 7A", "Thursday", "13:30", "15:00", "S107", "Advance Database Systems", "Nighat Usman", "01 Hr Class"),
    ("BCS 7A", "Thursday", "15:00", "16:30", "S206", "Statistics and Probability Theory", "Dr. Shaista Jawad", ""),

    # BCS 7B (Page 30)
    ("BCS 7B", "Monday", "09:00", "10:30", "S101", "Data Science Fundamentals", "Dr. Fiaz Gul Khan", "01 Hr Class"),
    ("BCS 7B", "Monday", "10:30", "12:00", "S313", "Advance Database Systems", "Nighat Usman", "01 Hr Class"),
    ("BCS 7B", "Monday", "12:00", "15:00", "C312", "Compiler Construction", "Muniba Firdous", ""),
    ("BCS 7B", "Monday", "15:00", "16:30", "C312", "DevOps for Cloud Computing", "Mazhar Bukhari", ""),
    ("BCS 7B", "Tuesday", "09:00", "10:30", "C202", "Data Science Fundamentals", "Dr. Fiaz Gul Khan", "01 Hr Class"),
    ("BCS 7B", "Tuesday", "10:30", "12:00", "C202", "Compiler Construction", "Muniba Firdous", "01 Hr Class"),
    ("BCS 7B", "Tuesday", "13:30", "15:00", "C202", "DevOps for Cloud Computing", "Mazhar Bukhari", "01 Hr Class"),
    ("BCS 7B", "Tuesday", "15:00", "16:30", "S208", "DevOps for Cloud Computing", "Mazhar Bukhari", ""),
    ("BCS 7B", "Wednesday", "09:00", "12:00", "S208", "Advance Database Systems", "Nighat Usman", ""),
    ("BCS 7B", "Wednesday", "12:00", "13:30", "S204", "Statistics and Probability Theory", "Dr. Shaista Jawad", ""),
    ("BCS 7B", "Wednesday", "13:30", "15:00", "S211", "DevOps for Cloud Computing", "Mazhar Bukhari", "01 Hr Class"),
    ("BCS 7B", "Thursday", "09:00", "10:30", "C211", "Compiler Construction", "Muniba Firdous", "01 Hr Class"),
    ("BCS 7B", "Thursday", "10:30", "12:00", "C204", "Statistics and Probability Theory", "Dr. Shaista Jawad", ""),
    ("BCS 7B", "Thursday", "12:00", "13:30", "C211", "Advance Database Systems", "Nighat Usman", "01 Hr Class"),
    ("BCS 7B", "Thursday", "13:30", "16:30", "C304", "Data Science Fundamentals", "Dr. Fiaz Gul Khan", ""),

    # BCS 7C (Page 31)
    ("BCS 7C", "Monday", "09:00", "10:30", "S311", "Data Science Fundamentals", "Sara Shafique", "01 Hr Class"),
    ("BCS 7C", "Monday", "10:30", "12:00", "S105", "Data Science Fundamentals", "Sara Shafique", "01 Hr Class"),
    ("BCS 7C", "Monday", "13:30", "16:30", "S304", "Advance Database Systems", "Gul E Laraib", ""),
    ("BCS 7C", "Tuesday", "09:00", "10:30", "S101", "Compiler Construction", "Muniba Firdous", "01 Hr Class"),
    ("BCS 7C", "Tuesday", "10:30", "13:30", "S101", "Game Development", "Dr. Muhammad Ibtisam Gul", "01 Hr Class"),
    ("BCS 7C", "Tuesday", "13:30", "16:30", "S304", "Data Science Fundamentals", "Sara Shafique", ""),
    ("BCS 7C", "Wednesday", "09:00", "10:30", "S311", "Statistics and Probability Theory", "Ossam Chohan", ""),
    ("BCS 7C", "Wednesday", "10:30", "13:30", "S311", "Advance Database Systems", "Gul E Laraib", "01 Hr Class"),
    ("BCS 7C", "Wednesday", "13:30", "16:30", "S208", "Compiler Construction", "Muniba Firdous", ""),
    ("BCS 7C", "Thursday", "10:30", "12:00", "S211", "Compiler Construction", "Muniba Firdous", "01 Hr Class"),
    ("BCS 7C", "Thursday", "12:00", "13:30", "S203", "Statistics and Probability Theory", "Ossam Chohan", ""),
    ("BCS 7C", "Thursday", "13:30", "16:30", "S304", "Game Development", "Dr. Muhammad Ibtisam Gul", ""),

    # BCS 7R (Page 32)
    ("BCS 7R", "Monday", "16:30", "18:00", "S103", "Compiler Construction", "Kainat Khalid", "01 Hr Class"),
    ("BCS 7R", "Tuesday", "16:30", "18:00", "S304", "Compiler Construction", "Kainat Khalid", ""),
    ("BCS 7R", "Wednesday", "16:30", "18:00", "S102", "Compiler Construction", "Kainat Khalid", ""),
    ("BCS 7R", "Thursday", "16:30", "18:00", "S311", "Compiler Construction", "Kainat Khalid", "01 Hr Class"),

    # BCS 8A (Page 33)
    ("BCS 8A", "Monday", "10:30", "12:00", "S107", "Human Resource Management", "Abida Jadoon", ""),
    ("BCS 8A", "Monday", "13:30", "16:30", "C206", "Applied Physics", "Jawad Ahmad", ""),
    ("BCS 8A", "Tuesday", "10:30", "12:00", "C108", "Parallel and Distributed Computing", "Rabbiya Hameed", "01 Hr Class"),
    ("BCS 8A", "Tuesday", "12:00", "13:30", "C312", "Parallel and Distributed Computing", "Rabbiya Hameed", ""),
    ("BCS 8A", "Tuesday", "13:30", "16:30", "S105", "Applied Physics", "Jawad Ahmad", "01 Hr Class"),
    ("BCS 8A", "Wednesday", "09:00", "10:30", "C303", "Parallel and Distributed Computing", "Rabbiya Hameed", ""),
    ("BCS 8A", "Wednesday", "10:30", "12:00", "C204", "Parallel and Distributed Computing", "Rabbiya Hameed", "01 Hr Class"),
    ("BCS 8A", "Thursday", "12:00", "13:30", "C205", "HCI and Computer Graphics", "Syed Shahab Zarin", "01 Hr Class"),
    ("BCS 8A", "Thursday", "15:00", "16:30", "S313", "Arabic", "Gulab Zar Khan (VF)", ""),
    ("BCS 8A", "Friday", "13:30", "16:30", "S108", "HCI and Computer Graphics", "Syed Shahab Zarin", ""),

    # BCS 8B (Page 34)
    ("BCS 8B", "Monday", "12:00", "13:30", "S101", "Parallel and Distributed Computing", "Rabbiya Hameed", "01 Hr Class"),
    ("BCS 8B", "Monday", "13:30", "15:00", "S208", "Parallel and Distributed Computing", "Rabbiya Hameed", ""),
    ("BCS 8B", "Wednesday", "10:30", "12:00", "S313", "Human Resource Management", "Abida Jadoon", ""),
    ("BCS 8B", "Wednesday", "13:30", "15:00", "S101", "Arabic", "Muhammad Adnan (VF)", ""),
    ("BCS 8B", "Thursday", "09:00", "10:30", "C312", "Parallel and Distributed Computing", "Rabbiya Hameed", ""),
    ("BCS 8B", "Thursday", "10:30", "12:00", "S207", "Parallel and Distributed Computing", "Rabbiya Hameed", "01 Hr Class"),
    ("BCS 8B", "Thursday", "13:30", "15:00", "S104", "Arabic", "Muhammad Adnan (VF)", ""),
    ("BCS 8B", "Thursday", "15:00", "16:30", "S311", "Human Resource Management", "Abida Jadoon", ""),

    # BCS 8C (Page 35)
    ("BCS 8C", "Monday", "09:00", "10:30", "S202", "Human Resource Management", "Abida Jadoon", ""),
    ("BCS 8C", "Monday", "12:00", "13:30", "S202", "Arabic", "Muhammad Adnan (VF)", ""),
    ("BCS 8C", "Tuesday", "09:00", "10:30", "S311", "Parallel and Distributed Computing", "Ahsan Khan Jadoon (VF)", "01 Hr Class"),
    ("BCS 8C", "Tuesday", "12:00", "13:30", "S108", "Parallel and Distributed Computing", "Ahsan Khan Jadoon (VF)", ""),
    ("BCS 8C", "Wednesday", "12:00", "13:30", "S107", "Arabic", "Muhammad Adnan (VF)", ""),
    ("BCS 8C", "Wednesday", "13:30", "15:00", "S207", "Human Resource Management", "Abida Jadoon", ""),
    ("BCS 8C", "Thursday", "12:00", "13:30", "C202", "Parallel and Distributed Computing", "Ahsan Khan Jadoon (VF)", "01 Hr Class"),
    ("BCS 8C", "Thursday", "15:00", "16:30", "C107", "Parallel and Distributed Computing", "Ahsan Khan Jadoon (VF)", ""),

    # BCS 8R (Page 36)
    ("BCS 8R", "Monday", "16:30", "18:00", "S104", "Object Oriented Programming", "Omer Iqbal (VF)", ""),
    ("BCS 8R", "Tuesday", "16:30", "18:00", "S206", "Object Oriented Programming", "Omer Iqbal (VF)", ""),
    ("BCS 8R", "Wednesday", "16:30", "18:00", "S108", "Object Oriented Programming", "Omer Iqbal (VF)", ""),
    ("BCS 8R", "Thursday", "16:30", "18:00", "S108", "Object Oriented Programming", "Omer Iqbal (VF)", ""),

    # BCS 9A (Page 37)
    ("BCS 9A", "Monday", "10:30", "12:00", "C210", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", "01 Hr Class"),
    ("BCS 9A", "Tuesday", "09:00", "10:30", "S205", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", "01 Hr Class"),
    ("BCS 9A", "Tuesday", "10:30", "12:00", "C211", "Artificial Intelligence", "Ghanwa Batool", "01 Hr Class"),
    ("BCS 9A", "Tuesday", "12:00", "13:30", "C106", "Software Engineering", "Faiza Hameed", ""),
    ("BCS 9A", "Wednesday", "09:00", "10:30", "S103", "Artificial Intelligence", "Aisha", "01 Hr Class"),
    ("BCS 9A", "Wednesday", "10:30", "12:00", "S205", "Artificial Intelligence", "Ghanwa Batool", "01 Hr Class"),
    ("BCS 9A", "Thursday", "09:00", "12:00", "S304", "Artificial Intelligence", "Ghanwa Batool", ""),
    ("BCS 9A", "Thursday", "13:30", "15:00", "C205", "Artificial Intelligence", "Aisha", "01 Hr Class"),
    ("BCS 9A", "Thursday", "15:00", "16:30", "C202", "Fundamentals of Psychology", "Saba Rehman (VF)", "01 Hr Class"),
    ("BCS 9A", "Friday", "09:00", "12:00", "C107", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", ""),
    ("BCS 9A", "Friday", "13:30", "16:30", "C103", "Artificial Intelligence", "Aisha", ""),

    # BCS 9R (Page 38)
    ("BCS 9R", "Monday", "16:30", "18:00", "S205", "Differential Equations", "Dr. Saeed Ullah Jan", ""),
    ("BCS 9R", "Tuesday", "16:30", "18:00", "S205", "Differential Equations", "Dr. Saeed Ullah Jan", ""),
    ("BCS 9R", "Friday", "10:30", "12:00", "S107", "Communication Skills", "Muneeba Sehr (VF)", ""),
    ("BCS 9R", "Friday", "12:00", "13:30", "S205", "Communication Skills", "Muneeba Sehr (VF)", ""),

    # BCS 10A (Page 1)
    ("BCS 10A", "Monday", "09:00", "12:00", "S108", "HCI and Computer Graphics", "Faiza Hameed", ""),
    ("BCS 10A", "Monday", "13:30", "15:00", "S104", "Advanced Programming", "Laiba Noor", "01 Hr Class"),
    ("BCS 10A", "Monday", "15:00", "16:30", "C204", "Advanced Programming", "Nida Shafique", "01 Hr Class"),
    ("BCS 10A", "Tuesday", "09:00", "10:30", "S203", "HCI and Computer Graphics", "Faiza Hameed", "01 Hr Class"),
    ("BCS 10A", "Tuesday", "10:30", "12:00", "S202", "Advanced Programming", "Amen Faridoon", "01 Hr Class"),
    ("BCS 10A", "Tuesday", "13:30", "15:00", "S101", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", "01 Hr Class"),
    ("BCS 10A", "Tuesday", "15:00", "16:30", "C108", "Professional Practices", "Aniqa Zaman (engineer)", "01 Hr Class"),
    ("BCS 10A", "Tuesday", "16:30", "18:00", "S203", "Computer Networks", "Riasat Khan (VF)", "01 Hr Class"),
    ("BCS 10A", "Wednesday", "09:00", "12:00", "C107", "Advanced Programming", "Amen Faridoon", ""),
    ("BCS 10A", "Wednesday", "12:00", "15:00", "C107", "Advanced Programming", "Laiba Noor", ""),
    ("BCS 10A", "Wednesday", "15:00", "16:30", "S206", "HCI and Computer Graphics", "Faiza Hameed", "01 Hr Class"),
    ("BCS 10A", "Wednesday", "16:30", "18:00", "S207", "Computer Networks", "Riasat Khan (VF)", "01 Hr Class"),
    ("BCS 10A", "Thursday", "12:00", "13:30", "S206", "Advanced Programming", "Amen Faridoon", "01 Hr Class"),
    ("BCS 10A", "Thursday", "16:30", "18:00", "S303", "Computer Networks", "Riasat Khan (VF)", ""),
    ("BCS 10A", "Friday", "09:00", "12:00", "S108", "HCI and Computer Graphics", "Faiza Hameed", ""),
    ("BCS 10A", "Friday", "13:30", "15:00", "C208", "Advanced Programming", "Laiba Noor", "01 Hr Class"),
    ("BCS 10A", "Friday", "15:00", "16:30", "C304", "Computer Organization and Assembly Language", "Muhammad Ali Faisal", ""),
    ("BCS 10A", "Friday", "16:30", "18:00", "S108", "Computer Networks", "Riasat Khan (VF)", ""),

    # BCS 10B (Page 2)
    ("BCS 10B", "Monday", "10:30", "12:00", "C210", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", "01 Hr Class"),
    ("BCS 10B", "Monday", "13:30", "16:30", "S311", "Game Development", "Dr. Muhammad Ibtisam Gul", "01 Hr Class"),
    ("BCS 10B", "Tuesday", "09:00", "10:30", "S205", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", "01 Hr Class"),
    ("BCS 10B", "Wednesday", "13:30", "16:30", "S102", "Game Development", "Dr. Muhammad Ibtisam Gul", ""),
    ("BCS 10B", "Friday", "09:00", "12:00", "C107", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", ""),

    # BCS 10C (Page 3)
    ("BCS 10C", "Tuesday", "10:30", "13:30", "S101", "Game Development", "Dr. Muhammad Ibtisam Gul", "01 Hr Class"),
    ("BCS 10C", "Thursday", "13:30", "16:30", "S304", "Game Development", "Dr. Muhammad Ibtisam Gul", ""),

    # BCS 10R (Page 4)
    ("BCS 10R", "Monday", "16:30", "18:00", "S108", "Numerical Computations", "Muhammad Zubair", ""),
    ("BCS 10R", "Tuesday", "16:30", "18:00", "S103", "Numerical Computations", "Muhammad Zubair", "01 Hr Class"),
    ("BCS 10R", "Thursday", "16:30", "18:00", "S211", "Numerical Computations", "Muhammad Zubair", "01 Hr Class"),
    ("BCS 10R", "Friday", "16:30", "18:00", "S304", "Numerical Computations", "Muhammad Zubair", ""),
]

# BSE (Bachelor of Software Engineering) timetable entries across all 41 sections.
BSE_TIMETABLE: list[TimetableEntry] = [
    # BSE 1A (Page 7)
    ("BSE 1A", "Monday", "10:30", "12:00", "C106", "Pre-Calculus I", "Dr. Muhammad Ayub", ""),
    ("BSE 1A", "Monday", "13:30", "16:30", "C211", "Applied Physics", "Shahid Hussain (Senior Eng)", "01 Hr Class"),
    ("BSE 1A", "Tuesday", "09:00", "10:30", "C106", "Applications of Information and Communication Technologies", "Malik Adnan Jaleel", "01 Hr Class"),
    ("BSE 1A", "Tuesday", "10:30", "12:00", "C106", "Pre-Calculus I", "Dr. Muhammad Ayub", ""),
    ("BSE 1A", "Tuesday", "13:30", "15:00", "C106", "Functional English", "Zainab Gul (VF)", ""),
    ("BSE 1A", "Wednesday", "09:00", "12:00", "C103", "Applications of Information and Communication Technologies", "Malik Adnan Jaleel", ""),
    ("BSE 1A", "Wednesday", "13:30", "15:00", "C104", "Functional English", "Zainab Gul (VF)", ""),
    ("BSE 1A", "Wednesday", "15:00", "16:30", "C104", "Discrete Structures", "Kainat Khalid", ""),
    ("BSE 1A", "Thursday", "10:30", "12:00", "C106", "Applications of Information and Communication Technologies", "Malik Adnan Jaleel", "01 Hr Class"),
    ("BSE 1A", "Thursday", "13:30", "16:30", "C206", "Applied Physics", "Shahid Hussain (Senior Eng)", ""),
    ("BSE 1A", "Friday", "10:30", "12:00", "C106", "Discrete Structures", "Kainat Khalid", ""),
    ("BSE 1A", "Friday", "13:30", "16:30", "C106", "Fundamentals of Psychology", "Asma Batool (VF)", "01 Hr Class"),

    # BSE 1B (Page 8)
    ("BSE 1B", "Monday", "09:00", "10:30", "S205", "Pre-Calculus I", "Dr. Muhammad Ayub", ""),
    ("BSE 1B", "Monday", "10:30", "12:00", "S204", "Applications of Information and Communication Technologies", "Dr. Rab Nawaz", "01 Hr Class"),
    ("BSE 1B", "Monday", "13:30", "16:30", "S204", "Fundamentals of Psychology", "Asma Batool (VF)", "01 Hr Class"),
    ("BSE 1B", "Tuesday", "09:00", "10:30", "C105", "Pre-Calculus I", "Dr. Muhammad Ayub", ""),
    ("BSE 1B", "Tuesday", "10:30", "12:00", "S103", "Applications of Information and Communication Technologies", "Dr. Rab Nawaz", "01 Hr Class"),
    ("BSE 1B", "Tuesday", "13:30", "15:00", "S204", "Discrete Structures", "Sana Malik", ""),
    ("BSE 1B", "Wednesday", "13:30", "15:00", "S202", "Discrete Structures", "Sana Malik", ""),
    ("BSE 1B", "Thursday", "09:00", "12:00", "C206", "Applied Physics", "Shahid Hussain (Senior Eng)", ""),
    ("BSE 1B", "Thursday", "13:30", "16:30", "S312", "Applications of Information and Communication Technologies", "Dr. Rab Nawaz", ""),
    ("BSE 1B", "Friday", "10:30", "13:30", "C202", "Applied Physics", "Shahid Hussain (Senior Eng)", "01 Hr Class"),
    ("BSE 1B", "Friday", "13:30", "15:00", "S206", "Functional English", "Rashid Ahmed Shah (VF)", ""),
    ("BSE 1B", "Friday", "15:00", "16:30", "S107", "Functional English", "Rashid Ahmed Shah (VF)", ""),

    # BSE 1C (Page 9)
    ("BSE 1C", "Monday", "12:00", "13:30", "S313", "Functional English", "Sehrish Bibi (VF)", ""),
    ("BSE 1C", "Monday", "15:00", "16:30", "S205", "Applications of Information and Communication Technologies", "Dr. Rab Nawaz", "01 Hr Class"),
    ("BSE 1C", "Tuesday", "13:30", "16:30", "S108", "Applications of Information and Communication Technologies", "Dr. Rab Nawaz", ""),
    ("BSE 1C", "Wednesday", "09:00", "10:30", "S207", "Applications of Information and Communication Technologies", "Dr. Rab Nawaz", "01 Hr Class"),
    ("BSE 1C", "Wednesday", "10:30", "12:00", "C106", "Discrete Structures", "Sana Malik", ""),
    ("BSE 1C", "Wednesday", "13:30", "16:30", "C106", "Applied Physics", "Dr. Shahid Khan", "01 Hr Class"),
    ("BSE 1C", "Thursday", "09:00", "10:30", "C203", "Discrete Structures", "Sana Malik", ""),
    ("BSE 1C", "Thursday", "12:00", "13:30", "C106", "Functional English", "Sehrish Bibi (VF)", ""),
    ("BSE 1C", "Friday", "09:00", "12:00", "C206", "Applied Physics", "Dr. Shahid Khan", ""),
    ("BSE 1C", "Friday", "13:30", "16:30", "S105", "Fundamentals of Psychology", "Jawahir Tabassum (VF)", "01 Hr Class"),

    # BSE 1D (Page 10)
    ("BSE 1D", "Monday", "12:00", "15:00", "C107", "Applications of Information and Communication Technologies", "Rabbia Qazi", ""),
    ("BSE 1D", "Monday", "15:00", "16:30", "S207", "Functional English", "Kashif jamil (VF)", ""),
    ("BSE 1D", "Tuesday", "12:00", "15:00", "C206", "Applied Physics", "Dr. Shahid Khan", ""),
    ("BSE 1D", "Wednesday", "12:00", "13:30", "C211", "Applications of Information and Communication Technologies", "Rabbia Qazi", "01 Hr Class"),
    ("BSE 1D", "Wednesday", "13:30", "15:00", "C202", "Fundamentals of Psychology", "Asma Batool (VF)", "01 Hr Class"),
    ("BSE 1D", "Wednesday", "15:00", "16:30", "C108", "Fundamentals of Psychology", "Asma Batool (VF)", "01 Hr Class"),
    ("BSE 1D", "Thursday", "12:00", "13:30", "S204", "Discrete Structures", "Kainat Khalid", ""),
    ("BSE 1D", "Thursday", "15:00", "16:30", "C106", "Functional English", "Kashif jamil (VF)", ""),
    ("BSE 1D", "Friday", "09:00", "10:30", "S206", "Discrete Structures", "Kainat Khalid", ""),
    ("BSE 1D", "Friday", "10:30", "12:00", "S206", "Applications of Information and Communication Technologies", "Rabbia Qazi", "01 Hr Class"),
    ("BSE 1D", "Friday", "13:30", "16:30", "S204", "Applied Physics", "Dr. Shahid Khan", "01 Hr Class"),

    # BSE 2A (Page 11)
    ("BSE 2A", "Monday", "12:00", "13:30", "C104", "Technical and Business Writing", "Zainab Gul (VF)", ""),
    ("BSE 2A", "Monday", "13:30", "16:30", "C205", "Applied Physics", "Saima Ali", "01 Hr Class"),
    ("BSE 2A", "Tuesday", "09:00", "10:30", "S105", "Discrete Structures", "Dr. Jawad Khan", ""),
    ("BSE 2A", "Tuesday", "10:30", "12:00", "S105", "Object Oriented Programming", "Sumair Khan", ""),
    ("BSE 2A", "Tuesday", "13:30", "16:30", "C105", "Understanding of Holy Quran - I (Fehm-e-Quran-I)", "Usman Waheed (VF)", ""),
    ("BSE 2A", "Wednesday", "13:30", "15:00", "S313", "Pre-Calculus II", "Dr. Usman Ashraf", ""),
    ("BSE 2A", "Wednesday", "15:00", "16:30", "S105", "Technical and Business Writing", "Zainab Gul (VF)", ""),
    ("BSE 2A", "Thursday", "10:30", "13:30", "C312", "Object Oriented Programming", "Sumair Khan", ""),
    ("BSE 2A", "Thursday", "13:30", "15:00", "S205", "Pre-Calculus II", "Dr. Usman Ashraf", ""),
    ("BSE 2A", "Friday", "09:00", "10:30", "C203", "Object Oriented Programming", "Sumair Khan", ""),
    ("BSE 2A", "Friday", "10:30", "12:00", "C203", "Discrete Structures", "Dr. Jawad Khan", ""),
    ("BSE 2A", "Friday", "13:30", "16:30", "C206", "Applied Physics", "Saima Ali", ""),

    # BSE 2B (Page 12)
    ("BSE 2B", "Monday", "09:00", "12:00", "S303", "Object Oriented Programming", "Sumair Khan", ""),
    ("BSE 2B", "Monday", "12:00", "13:30", "S103", "Discrete Structures", "Aatikah Rasool", ""),
    ("BSE 2B", "Monday", "15:00", "16:30", "S101", "Technical and Business Writing", "Zahida Ismat (VF)", ""),
    ("BSE 2B", "Tuesday", "09:00", "12:00", "C206", "Applied Physics", "Jawad Ahmad", ""),
    ("BSE 2B", "Tuesday", "13:30", "16:30", "C105", "Understanding of Holy Quran - I (Fehm-e-Quran-I)", "Usman Waheed (VF)", ""),
    ("BSE 2B", "Wednesday", "09:00", "10:30", "S107", "Object Oriented Programming", "Sumair Khan", ""),
    ("BSE 2B", "Wednesday", "12:00", "13:30", "S104", "Pre-Calculus II", "Dr. Usman Ashraf", ""),
    ("BSE 2B", "Wednesday", "13:30", "15:00", "S103", "Technical and Business Writing", "Zahida Ismat (VF)", ""),
    ("BSE 2B", "Thursday", "12:00", "13:30", "S104", "Pre-Calculus II", "Dr. Usman Ashraf", ""),
    ("BSE 2B", "Thursday", "13:30", "16:30", "S103", "Applied Physics", "Jawad Ahmad", "01 Hr Class"),
    ("BSE 2B", "Friday", "09:00", "10:30", "S104", "Discrete Structures", "Aatikah Rasool", ""),
    ("BSE 2B", "Friday", "13:30", "15:00", "S103", "Object Oriented Programming", "Sumair Khan", ""),

    # BSE 2C (Page 13)
    ("BSE 2C", "Monday", "09:00", "12:00", "C303", "Object Oriented Programming", "Sana Malik", ""),
    ("BSE 2C", "Monday", "13:30", "16:30", "C206", "Applied Physics", "Jawad Ahmad", ""),
    ("BSE 2C", "Tuesday", "12:00", "13:30", "S203", "Technical and Business Writing", "Zahida Ismat (VF)", ""),
    ("BSE 2C", "Tuesday", "13:30", "16:30", "S105", "Applied Physics", "Jawad Ahmad", "01 Hr Class"),
    ("BSE 2C", "Wednesday", "10:30", "12:00", "S203", "Discrete Structures", "Muhammad Ali Khan", ""),
    ("BSE 2C", "Wednesday", "15:00", "16:30", "C205", "Technical and Business Writing", "Zahida Ismat (VF)", ""),
    ("BSE 2C", "Thursday", "09:00", "10:30", "C106", "Discrete Structures", "Muhammad Ali Khan", ""),
    ("BSE 2C", "Thursday", "10:30", "12:00", "S101", "Object Oriented Programming", "Sana Malik", ""),
    ("BSE 2C", "Friday", "10:30", "12:00", "S205", "Object Oriented Programming", "Sana Malik", ""),
    ("BSE 2C", "Friday", "13:30", "16:30", "S104", "Understanding of Holy Quran - I (Fehm-e-Quran-I)", "Dr. Muhammad Naeem Saddique (VF)", ""),

    # BSE 2R (Page 14)
    ("BSE 2R", "Monday", "16:30", "18:00", "S105", "Programming Fundamentals", "Gul E Laraib", ""),
    ("BSE 2R", "Tuesday", "16:30", "18:00", "S312", "Programming Fundamentals", "Gul E Laraib", ""),
    ("BSE 2R", "Wednesday", "16:30", "18:00", "S303", "Programming Fundamentals", "Gul E Laraib", ""),
    ("BSE 2R", "Thursday", "16:30", "18:00", "S104", "Programming Fundamentals", "Gul E Laraib", ""),

    # BSE 3A (Page 15)
    ("BSE 3A", "Monday", "09:00", "10:30", "C204", "Software Engineering", "Ahsan Riaz", ""),
    ("BSE 3A", "Monday", "12:00", "15:00", "C207", "Fundamentals of Digital Logic Design", "Naseer Khan", ""),
    ("BSE 3A", "Tuesday", "09:00", "12:00", "S312", "Data Structures", "Dr. Imran Ali Khan", ""),
    ("BSE 3A", "Tuesday", "13:30", "16:30", "S104", "Understanding of Holy Quran - II (Fehm-e-Quran-II)", "Asma Abdul Hameed (VF)", ""),
    ("BSE 3A", "Wednesday", "09:00", "10:30", "C208", "Calculus and Analytic Geometry", "Sameera Bano", ""),
    ("BSE 3A", "Wednesday", "10:30", "12:00", "C208", "Software Engineering", "Ahsan Riaz", ""),
    ("BSE 3A", "Wednesday", "13:30", "15:00", "C208", "Data Structures", "Dr. Imran Ali Khan", ""),
    ("BSE 3A", "Wednesday", "15:00", "16:30", "S203", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BSE 3A", "Thursday", "09:00", "12:00", "S312", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BSE 3A", "Thursday", "13:30", "15:00", "C208", "Data Structures", "Dr. Imran Ali Khan", ""),
    ("BSE 3A", "Thursday", "15:00", "16:30", "C208", "Calculus and Analytic Geometry", "Sameera Bano", ""),
    ("BSE 3A", "Friday", "10:30", "12:00", "S203", "Database Systems", "Syed Zulqarnain Arif", ""),
    ("BSE 3A", "Friday", "13:30", "16:30", "C205", "Fundamentals of Digital Logic Design", "Naseer Khan", "01 Hr Class"),

    # BSE 3B (Page 16)
    ("BSE 3B", "Monday", "09:00", "12:00", "C103", "Database Systems", "Mehwish Sabir", ""),
    ("BSE 3B", "Monday", "13:30", "16:30", "S203", "Fundamentals of Digital Logic Design", "Dr. Syed Wajahat Ali", "01 Hr Class"),
    ("BSE 3B", "Tuesday", "09:00", "12:00", "C207", "Fundamentals of Digital Logic Design", "Dr. Syed Wajahat Ali", ""),
    ("BSE 3B", "Tuesday", "12:00", "13:30", "S104", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 3B", "Tuesday", "13:30", "16:30", "S104", "Understanding of Holy Quran - II (Fehm-e-Quran-II)", "Asma Abdul Hameed (VF)", ""),
    ("BSE 3B", "Wednesday", "10:30", "12:00", "S204", "Database Systems", "Mehwish Sabir", ""),
    ("BSE 3B", "Wednesday", "13:30", "16:30", "S108", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 3B", "Thursday", "09:00", "10:30", "S103", "Database Systems", "Mehwish Sabir", ""),
    ("BSE 3B", "Thursday", "10:30", "12:00", "S103", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 3B", "Thursday", "12:00", "13:30", "S105", "Calculus and Analytic Geometry", "Sameera Bano", ""),
    ("BSE 3B", "Thursday", "15:00", "16:30", "S105", "Software Engineering", "Areej Bashir", ""),
    ("BSE 3B", "Friday", "10:30", "12:00", "C204", "Calculus and Analytic Geometry", "Sameera Bano", ""),
    ("BSE 3B", "Friday", "13:30", "15:00", "C203", "Software Engineering", "Areej Bashir", ""),

    # BSE 3C (Page 17)
    ("BSE 3C", "Monday", "12:00", "13:30", "S206", "Software Engineering", "Qazi Muhammad Shaheer", ""),
    ("BSE 3C", "Monday", "13:30", "16:30", "C303", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 3C", "Tuesday", "09:00", "12:00", "C103", "Database Systems", "Mehwish Sabir", ""),
    ("BSE 3C", "Tuesday", "13:30", "16:30", "S311", "Fundamentals of Digital Logic Design", "Dr. Syed Wajahat Ali", "01 Hr Class"),
    ("BSE 3C", "Wednesday", "10:30", "12:00", "S107", "Calculus and Analytic Geometry", "Dr. Anwar Zeb", ""),
    ("BSE 3C", "Wednesday", "12:00", "13:30", "C204", "Database Systems", "Mehwish Sabir", ""),
    ("BSE 3C", "Wednesday", "13:30", "16:30", "C207", "Fundamentals of Digital Logic Design", "Dr. Syed Wajahat Ali", ""),
    ("BSE 3C", "Thursday", "09:00", "10:30", "C105", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 3C", "Thursday", "12:00", "13:30", "C105", "Calculus and Analytic Geometry", "Dr. Anwar Zeb", ""),
    ("BSE 3C", "Thursday", "13:30", "16:30", "C105", "Understanding of Holy Quran - II (Fehm-e-Quran-II)", "Dr. Muhammad Naeem Saddique (VF)", ""),
    ("BSE 3C", "Friday", "09:00", "10:30", "C208", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 3C", "Friday", "10:30", "12:00", "C208", "Database Systems", "Mehwish Sabir", ""),
    ("BSE 3C", "Friday", "15:00", "16:30", "S103", "Software Engineering", "Qazi Muhammad Shaheer", ""),

    # BSE 3R (Page 18)
    ("BSE 3R", "Monday", "16:30", "18:00", "S102", "Object Oriented Programming", "Fuzel Jamil", ""),
    ("BSE 3R", "Tuesday", "16:30", "18:00", "S303", "Object Oriented Programming", "Fuzel Jamil", ""),
    ("BSE 3R", "Wednesday", "16:30", "18:00", "S204", "Object Oriented Programming", "Fuzel Jamil", ""),
    ("BSE 3R", "Thursday", "16:30", "18:00", "S105", "Object Oriented Programming", "Fuzel Jamil", ""),

    # BSE 4A (Page 19)
    ("BSE 4A", "Monday", "09:00", "10:30", "C106", "Information Security", "Muhammad Ahmed Mustafa", "01 Hr Class"),
    ("BSE 4A", "Monday", "10:30", "12:00", "C208", "Artificial Intelligence", "Areej Bashir", "01 Hr Class"),
    ("BSE 4A", "Monday", "13:30", "15:00", "S207", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 4A", "Tuesday", "09:00", "10:30", "C210", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 4A", "Tuesday", "10:30", "12:00", "C104", "Software Requirement Engineering", "Mazhar Bukhari", ""),
    ("BSE 4A", "Tuesday", "12:00", "13:30", "C104", "Artificial Intelligence", "Areej Bashir", "01 Hr Class"),
    ("BSE 4A", "Wednesday", "09:00", "12:00", "S108", "Artificial Intelligence", "Areej Bashir", ""),
    ("BSE 4A", "Wednesday", "12:00", "13:30", "S313", "Information Security", "Muhammad Ahmed Mustafa", "01 Hr Class"),
    ("BSE 4A", "Thursday", "09:00", "12:00", "S303", "Information Security", "Muhammad Ahmed Mustafa", ""),
    ("BSE 4A", "Thursday", "12:00", "13:30", "C104", "Software Requirement Engineering", "Mazhar Bukhari", ""),
    ("BSE 4A", "Thursday", "13:30", "16:30", "S211", "Professional Practices", "Aniqa Zaman (engineer)", "01 Hr Class"),
    ("BSE 4A", "Friday", "13:30", "16:30", "C312", "Computer Networks", "Ayesha Irshad", ""),

    # BSE 4B (Page 20)
    ("BSE 4B", "Monday", "09:00", "12:00", "C312", "Computer Networks", "Ayesha Irshad", ""),
    ("BSE 4B", "Tuesday", "12:00", "13:30", "C204", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 4B", "Tuesday", "13:30", "16:30", "C103", "Information Security", "Yasar Khan", ""),
    ("BSE 4B", "Wednesday", "09:00", "10:30", "C105", "Information Security", "Yasar Khan", "01 Hr Class"),
    ("BSE 4B", "Wednesday", "10:30", "12:00", "C203", "Software Requirement Engineering", "Mazhar Bukhari", ""),
    ("BSE 4B", "Wednesday", "13:30", "15:00", "C203", "Artificial Intelligence", "Areej Bashir", "01 Hr Class"),
    ("BSE 4B", "Thursday", "09:00", "10:30", "S105", "Artificial Intelligence", "Areej Bashir", "01 Hr Class"),
    ("BSE 4B", "Thursday", "10:30", "12:00", "S203", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 4B", "Thursday", "13:30", "15:00", "S105", "Software Requirement Engineering", "Mazhar Bukhari", ""),
    ("BSE 4B", "Thursday", "15:00", "16:30", "C210", "Information Security", "Yasar Khan", "01 Hr Class"),
    ("BSE 4B", "Friday", "09:00", "12:00", "C103", "Artificial Intelligence", "Areej Bashir", ""),
    ("BSE 4B", "Friday", "13:30", "16:30", "S203", "Professional Practices", "Muhammad Aftab", "01 Hr Class"),

    # BSE 4C (Page 21)
    ("BSE 4C", "Tuesday", "10:30", "12:00", "C211", "Artificial Intelligence", "Ghanwa Batool", "01 Hr Class"),
    ("BSE 4C", "Tuesday", "12:00", "13:30", "S103", "Computer Networks", "Muhammad Yasir", "01 Hr Class"),
    ("BSE 4C", "Tuesday", "13:30", "15:00", "S207", "Information Security", "Dr. Mazhar Ali", "01 Hr Class"),
    ("BSE 4C", "Tuesday", "15:00", "16:30", "S207", "Software Requirement Engineering", "Muhammad Javed Raza", ""),
    ("BSE 4C", "Wednesday", "10:30", "12:00", "S205", "Artificial Intelligence", "Ghanwa Batool", "01 Hr Class"),
    ("BSE 4C", "Wednesday", "12:00", "13:30", "S211", "Software Requirement Engineering", "Muhammad Javed Raza", ""),
    ("BSE 4C", "Wednesday", "13:30", "15:00", "S107", "Computer Networks", "Muhammad Yasir", "01 Hr Class"),
    ("BSE 4C", "Wednesday", "15:00", "16:30", "S107", "Information Security", "Dr. Mazhar Ali", "01 Hr Class"),
    ("BSE 4C", "Thursday", "09:00", "12:00", "S304", "Artificial Intelligence", "Ghanwa Batool", ""),
    ("BSE 4C", "Thursday", "13:30", "16:30", "C312", "Computer Networks", "Muhammad Yasir", ""),
    ("BSE 4C", "Friday", "09:00", "12:00", "S103", "Professional Practices", "Muhammad Aftab", "01 Hr Class"),
    ("BSE 4C", "Friday", "13:30", "16:30", "S304", "Information Security", "Dr. Mazhar Ali", ""),

    # BSE 4R (Page 22)
    ("BSE 4R", "Tuesday", "16:30", "18:00", "S108", "Operating Systems", "Qazi Muhammad Shaheer", ""),
    ("BSE 4R", "Thursday", "16:30", "18:00", "S103", "Operating Systems", "Qazi Muhammad Shaheer", "01 Hr Class"),
    ("BSE 4R", "Friday", "12:00", "13:30", "S104", "Operating Systems", "Qazi Muhammad Shaheer", "01 Hr Class"),
    ("BSE 4R", "Friday", "16:30", "18:00", "S102", "Operating Systems", "Qazi Muhammad Shaheer", ""),

    # BSE 5A (Page 23)
    ("BSE 5A", "Monday", "09:00", "12:00", "S312", "Mobile Application Development", "Muhammad Javed Raza", ""),
    ("BSE 5A", "Monday", "12:00", "13:30", "S105", "Web Technologies", "Bushra Mushtaq", "01 Hr Class"),
    ("BSE 5A", "Monday", "15:00", "16:30", "C210", "Software Requirement Engineering", "Ayesha Amjid", ""),
    ("BSE 5A", "Tuesday", "09:00", "10:30", "C203", "Design and Analysis of Algorithms", "Ahmed Ali", ""),
    ("BSE 5A", "Tuesday", "10:30", "12:00", "C203", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", "01 Hr Class"),
    ("BSE 5A", "Tuesday", "12:00", "13:30", "C203", "Linear Algebra", "Dr. Akhter Rasheed", ""),
    ("BSE 5A", "Tuesday", "13:30", "15:00", "S203", "Mobile Application Development", "Muhammad Javed Raza", "01 Hr Class"),
    ("BSE 5A", "Wednesday", "10:30", "13:30", "C303", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", ""),
    ("BSE 5A", "Wednesday", "13:30", "16:30", "C103", "Web Technologies", "Bushra Mushtaq", ""),
    ("BSE 5A", "Thursday", "09:00", "10:30", "C210", "Design and Analysis of Algorithms", "Ahmed Ali", ""),
    ("BSE 5A", "Thursday", "10:30", "12:00", "C203", "Linear Algebra", "Dr. Akhter Rasheed", ""),
    ("BSE 5A", "Thursday", "12:00", "13:30", "C210", "Mobile Application Development", "Muhammad Javed Raza", "01 Hr Class"),
    ("BSE 5A", "Thursday", "13:30", "15:00", "S203", "Web Technologies", "Bushra Mushtaq", "01 Hr Class"),
    ("BSE 5A", "Friday", "09:00", "10:30", "S204", "Software Requirement Engineering", "Ayesha Amjid", ""),
    ("BSE 5A", "Friday", "10:30", "12:00", "S313", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", "01 Hr Class"),

    # BSE 5B (Page 24)
    ("BSE 5B", "Monday", "09:00", "12:00", "S208", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", ""),
    ("BSE 5B", "Monday", "12:00", "13:30", "S104", "Design and Analysis of Algorithms", "Ahmed Ali", ""),
    ("BSE 5B", "Monday", "15:00", "16:30", "S107", "Web Technologies", "Bushra Mushtaq", "01 Hr Class"),
    ("BSE 5B", "Tuesday", "09:00", "12:00", "S108", "Web Technologies", "Bushra Mushtaq", ""),
    ("BSE 5B", "Tuesday", "12:00", "13:30", "C210", "Design and Analysis of Algorithms", "Ahmed Ali", ""),
    ("BSE 5B", "Tuesday", "13:30", "15:00", "S103", "Linear Algebra", "Dr. Akhter Rasheed", ""),
    ("BSE 5B", "Wednesday", "09:00", "10:30", "S104", "Mobile Application Development", "Muhammad Javed Raza", "01 Hr Class"),
    ("BSE 5B", "Wednesday", "10:30", "12:00", "S105", "Web Technologies", "Bushra Mushtaq", "01 Hr Class"),
    ("BSE 5B", "Wednesday", "13:30", "15:00", "S204", "Software Requirement Engineering", "Ayesha Amjid", ""),
    ("BSE 5B", "Wednesday", "15:00", "16:30", "S103", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", "01 Hr Class"),
    ("BSE 5B", "Thursday", "09:00", "10:30", "S203", "Software Requirement Engineering", "Ayesha Amjid", ""),
    ("BSE 5B", "Thursday", "10:30", "12:00", "S205", "Mobile Application Development", "Muhammad Javed Raza", "01 Hr Class"),
    ("BSE 5B", "Thursday", "12:00", "13:30", "S205", "Linear Algebra", "Dr. Akhter Rasheed", ""),
    ("BSE 5B", "Friday", "09:00", "12:00", "S312", "Mobile Application Development", "Muhammad Javed Raza", ""),
    ("BSE 5B", "Friday", "12:00", "13:30", "C203", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", "01 Hr Class"),

    # BSE 5C (Page 25)
    ("BSE 5C", "Monday", "09:00", "10:30", "C205", "Linear Algebra", "Zahoor Muhammad", ""),
    ("BSE 5C", "Monday", "10:30", "12:00", "C210", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", "01 Hr Class"),
    ("BSE 5C", "Monday", "13:30", "16:30", "C103", "Mobile Application Development", "Ayesha Bibi", ""),
    ("BSE 5C", "Tuesday", "09:00", "10:30", "S205", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", "01 Hr Class"),
    ("BSE 5C", "Tuesday", "10:30", "12:00", "C210", "Web Technologies", "Muhammad Ali Khan", "01 Hr Class"),
    ("BSE 5C", "Tuesday", "13:30", "15:00", "C204", "Mobile Application Development", "Ayesha Bibi", "01 Hr Class"),
    ("BSE 5C", "Tuesday", "15:00", "16:30", "C210", "Software Requirement Engineering", "Sadaf Riaz", ""),
    ("BSE 5C", "Wednesday", "09:00", "10:30", "C205", "Mobile Application Development", "Ayesha Bibi", "01 Hr Class"),
    ("BSE 5C", "Wednesday", "10:30", "12:00", "S207", "Linear Algebra", "Zahoor Muhammad", ""),
    ("BSE 5C", "Wednesday", "12:00", "13:30", "S207", "Web Technologies", "Muhammad Ali Khan", "01 Hr Class"),
    ("BSE 5C", "Wednesday", "15:00", "16:30", "S207", "Design and Analysis of Algorithms", "Nighat Usman", ""),
    ("BSE 5C", "Thursday", "09:00", "10:30", "C104", "Design and Analysis of Algorithms", "Nighat Usman", ""),
    ("BSE 5C", "Thursday", "10:30", "12:00", "C104", "Software Requirement Engineering", "Sadaf Riaz", ""),
    ("BSE 5C", "Thursday", "13:30", "16:30", "C103", "Web Technologies", "Muhammad Ali Khan", ""),
    ("BSE 5C", "Friday", "09:00", "12:00", "C107", "Computer Organization and Assembly Language", "Dr. Zia ur Rehman", ""),

    # BSE 6A (Page 26)
    ("BSE 6A", "Monday", "09:00", "12:00", "S102", "Software Quality Engineering", "Mukhtiar Zamin", ""),
    ("BSE 6A", "Monday", "13:30", "16:30", "S311", "Game Development", "Dr. Muhammad Ibtisam Gul", "01 Hr Class"),
    ("BSE 6A", "Tuesday", "12:00", "13:30", "S311", "Software Quality Engineering", "Mukhtiar Zamin", "01 Hr Class"),
    ("BSE 6A", "Tuesday", "13:30", "16:30", "S102", "Machine Learning Fundamentals", "Dr. Osman Khalid", ""),
    ("BSE 6A", "Wednesday", "09:00", "10:30", "C106", "Topics in Software Engineering II", "Ghanwa Batool", ""),
    ("BSE 6A", "Wednesday", "12:00", "13:30", "C108", "Machine Learning Fundamentals", "Dr. Osman Khalid", "01 Hr Class"),
    ("BSE 6A", "Wednesday", "13:30", "16:30", "S102", "Game Development", "Dr. Muhammad Ibtisam Gul", ""),
    ("BSE 6A", "Thursday", "10:30", "12:00", "S202", "Statistics and Probability Theory", "Ossam Chohan", ""),
    ("BSE 6A", "Thursday", "13:30", "15:00", "S101", "Software Quality Engineering", "Mukhtiar Zamin", "01 Hr Class"),
    ("BSE 6A", "Thursday", "15:00", "16:30", "S205", "Software Design and Architecture", "Hifza Ali", ""),
    ("BSE 6A", "Friday", "09:00", "10:30", "C108", "Statistics and Probability Theory", "Ossam Chohan", ""),
    ("BSE 6A", "Friday", "10:30", "12:00", "C108", "Machine Learning Fundamentals", "Dr. Osman Khalid", "01 Hr Class"),
    ("BSE 6A", "Friday", "13:30", "15:00", "S107", "Topics in Software Engineering II", "Ghanwa Batool", ""),
    ("BSE 6A", "Friday", "15:00", "16:30", "S205", "Software Design and Architecture", "Hifza Ali", ""),

    # BSE 6B (Page 27)
    ("BSE 6B", "Monday", "10:30", "12:00", "S103", "Machine Learning Fundamentals", "Aatikah Rasool", "01 Hr Class"),
    ("BSE 6B", "Monday", "12:00", "13:30", "S203", "Topics in Software Engineering II", "Ghanwa Batool", ""),
    ("BSE 6B", "Tuesday", "09:00", "10:30", "S202", "Software Design and Architecture", "Rabbia Qazi", ""),
    ("BSE 6B", "Tuesday", "10:30", "12:00", "S205", "Machine Learning Fundamentals", "Aatikah Rasool", "01 Hr Class"),
    ("BSE 6B", "Tuesday", "12:00", "15:00", "C108", "Game Development", "Dr. Syed Faraz Ahmad", "01 Hr Class"),
    ("BSE 6B", "Tuesday", "15:00", "16:30", "S204", "Topics in Software Engineering II", "Ghanwa Batool", ""),
    ("BSE 6B", "Wednesday", "12:00", "13:30", "S206", "Statistics and Probability Theory", "Muhammad Asif Rafique", ""),
    ("BSE 6B", "Wednesday", "13:30", "15:00", "C108", "Software Quality Engineering", "Fizza Semab Nazli", "01 Hr Class"),
    ("BSE 6B", "Wednesday", "15:00", "16:30", "S313", "Software Design and Architecture", "Rabbia Qazi", ""),
    ("BSE 6B", "Thursday", "09:00", "10:30", "S206", "Software Quality Engineering", "Fizza Semab Nazli", "01 Hr Class"),
    ("BSE 6B", "Thursday", "10:30", "12:00", "S104", "Statistics and Probability Theory", "Muhammad Asif Rafique", ""),
    ("BSE 6B", "Thursday", "13:30", "16:30", "S303", "Game Development", "Dr. Syed Faraz Ahmad", ""),
    ("BSE 6B", "Friday", "09:00", "12:00", "S102", "Software Quality Engineering", "Fizza Semab Nazli", ""),
    ("BSE 6B", "Friday", "13:30", "16:30", "S303", "Machine Learning Fundamentals", "Aatikah Rasool", ""),

    # BSE 6C (Page 28)
    ("BSE 6C", "Monday", "09:00", "10:30", "S203", "Statistics and Probability Theory", "Muhammad Asif Rafique", ""),
    ("BSE 6C", "Monday", "10:30", "12:00", "S205", "Software Quality Engineering", "Fizza Semab Nazli", "01 Hr Class"),
    ("BSE 6C", "Monday", "13:30", "16:30", "S102", "Game Development", "Dr. Syed Faraz Ahmad", ""),
    ("BSE 6C", "Tuesday", "09:00", "12:00", "C107", "Software Quality Engineering", "Fizza Semab Nazli", ""),
    ("BSE 6C", "Tuesday", "12:00", "13:30", "S211", "Machine Learning Fundamentals", "Aatikah Rasool", "01 Hr Class"),
    ("BSE 6C", "Wednesday", "09:00", "12:00", "S102", "Machine Learning Fundamentals", "Aatikah Rasool", ""),
    ("BSE 6C", "Wednesday", "13:30", "15:00", "C204", "Game Development", "Dr. Syed Faraz Ahmad", "01 Hr Class"),
    ("BSE 6C", "Wednesday", "15:00", "16:30", "C210", "Game Development", "Dr. Syed Faraz Ahmad", "01 Hr Class"),
    ("BSE 6C", "Thursday", "09:00", "10:30", "C202", "Software Design and Architecture", "Rabbia Qazi", ""),
    ("BSE 6C", "Thursday", "10:30", "12:00", "C202", "Software Quality Engineering", "Fizza Semab Nazli", "01 Hr Class"),
    ("BSE 6C", "Thursday", "12:00", "13:30", "S202", "Statistics and Probability Theory", "Muhammad Asif Rafique", ""),
    ("BSE 6C", "Thursday", "13:30", "15:00", "S206", "Topics in Software Engineering II", "Rabbiya Hameed", ""),
    ("BSE 6C", "Friday", "09:00", "10:30", "C105", "Topics in Software Engineering II", "Rabbiya Hameed", ""),
    ("BSE 6C", "Friday", "10:30", "12:00", "C211", "Machine Learning Fundamentals", "Aatikah Rasool", "01 Hr Class"),
    ("BSE 6C", "Friday", "15:00", "16:30", "C104", "Software Design and Architecture", "Rabbia Qazi", ""),

    # BSE 6R (Page 29)
    ("BSE 6R", "Tuesday", "16:30", "18:00", "S203", "Computer Networks", "Riasat Khan (VF)", "01 Hr Class"),
    ("BSE 6R", "Wednesday", "16:30", "18:00", "S207", "Computer Networks", "Riasat Khan (VF)", "01 Hr Class"),
    ("BSE 6R", "Thursday", "16:30", "18:00", "S303", "Computer Networks", "Riasat Khan (VF)", ""),
    ("BSE 6R", "Friday", "16:30", "18:00", "S108", "Computer Networks", "Riasat Khan (VF)", ""),

    # BSE 7A (Page 30)
    ("BSE 7A", "Monday", "09:00", "10:30", "S105", "Software Construction and Development", "Hifza Ali", "01 Hr Class"),
    ("BSE 7A", "Monday", "10:30", "12:00", "C202", "Advanced Programming", "Laiba Noor", "01 Hr Class"),
    ("BSE 7A", "Monday", "12:00", "13:30", "C211", "Software Project Management", "Ahsan Riaz", "01 Hr Class"),
    ("BSE 7A", "Monday", "13:30", "16:30", "S108", "Data Science Fundamentals", "Iqra Sarfraz", ""),
    ("BSE 7A", "Tuesday", "09:00", "10:30", "S211", "Software Project Management", "Ahsan Riaz", "01 Hr Class"),
    ("BSE 7A", "Tuesday", "10:30", "12:00", "S207", "Software Construction and Development", "Hifza Ali", "01 Hr Class"),
    ("BSE 7A", "Tuesday", "12:00", "13:30", "S206", "Data Science Fundamentals", "Iqra Sarfraz", "01 Hr Class"),
    ("BSE 7A", "Tuesday", "13:30", "15:00", "S211", "Advanced Programming", "Laiba Noor", "01 Hr Class"),
    ("BSE 7A", "Wednesday", "09:00", "12:00", "C312", "Software Construction and Development", "Hifza Ali", ""),
    ("BSE 7A", "Wednesday", "13:30", "15:00", "S203", "Data Science Fundamentals", "Iqra Sarfraz", "01 Hr Class"),
    ("BSE 7A", "Thursday", "09:00", "12:00", "S208", "Software Project Management", "Ahsan Riaz", ""),
    ("BSE 7A", "Thursday", "13:30", "16:30", "S102", "Advanced Programming", "Laiba Noor", ""),
    ("BSE 7A", "Friday", "13:30", "16:30", "S101", "Technical and Business Writing", "Kashif jamil (VF)", ""),

    # BSE 7B (Page 31)
    ("BSE 7B", "Monday", "09:00", "12:00", "C304", "Data Science Fundamentals", "Iqra Sarfraz", ""),
    ("BSE 7B", "Monday", "13:30", "15:00", "S313", "Software Construction and Development", "Hifza Ali", "01 Hr Class"),
    ("BSE 7B", "Monday", "15:00", "16:30", "S103", "Software Project Management", "Ahsan Riaz", "01 Hr Class"),
    ("BSE 7B", "Tuesday", "09:00", "10:30", "S206", "Technical and Business Writing", "Muneeba Sehr (VF)", ""),
    ("BSE 7B", "Tuesday", "10:30", "12:00", "S202", "Advanced Programming", "Amen Faridoon", "01 Hr Class"),
    ("BSE 7B", "Tuesday", "12:00", "13:30", "S202", "Software Construction and Development", "Hifza Ali", "01 Hr Class"),
    ("BSE 7B", "Tuesday", "13:30", "15:00", "S202", "Data Science Fundamentals", "Iqra Sarfraz", "01 Hr Class"),
    ("BSE 7B", "Tuesday", "15:00", "16:30", "S103", "Software Project Management", "Ahsan Riaz", "01 Hr Class"),
    ("BSE 7B", "Wednesday", "09:00", "12:00", "C107", "Advanced Programming", "Amen Faridoon", ""),
    ("BSE 7B", "Wednesday", "13:30", "16:30", "C312", "Software Project Management", "Ahsan Riaz", ""),
    ("BSE 7B", "Thursday", "09:00", "12:00", "C107", "Software Construction and Development", "Hifza Ali", ""),
    ("BSE 7B", "Thursday", "12:00", "13:30", "S206", "Advanced Programming", "Amen Faridoon", "01 Hr Class"),
    ("BSE 7B", "Thursday", "13:30", "15:00", "S311", "Data Science Fundamentals", "Iqra Sarfraz", "01 Hr Class"),
    ("BSE 7B", "Thursday", "15:00", "16:30", "S107", "Technical and Business Writing", "Muneeba Sehr (VF)", ""),

    # BSE 7C (Page 32)
    ("BSE 7C", "Monday", "09:00", "12:00", "S304", "Software Construction and Development", "Ayesha Amjid", ""),
    ("BSE 7C", "Monday", "12:00", "13:30", "S211", "Advanced Programming", "Amen Faridoon", "01 Hr Class"),
    ("BSE 7C", "Monday", "15:00", "16:30", "S211", "Software Project Management", "Qazi Muhammad Shaheer", "01 Hr Class"),
    ("BSE 7C", "Tuesday", "09:00", "12:00", "S208", "Data Science Fundamentals", "Sara Shafique", ""),
    ("BSE 7C", "Tuesday", "13:30", "16:30", "C304", "Advanced Programming", "Amen Faridoon", ""),
    ("BSE 7C", "Wednesday", "09:00", "10:30", "S206", "Technical and Business Writing", "Muneeba Sehr (VF)", ""),
    ("BSE 7C", "Wednesday", "10:30", "12:00", "C104", "Data Science Fundamentals", "Sara Shafique", "01 Hr Class"),
    ("BSE 7C", "Wednesday", "12:00", "13:30", "C202", "Software Construction and Development", "Ayesha Amjid", "01 Hr Class"),
    ("BSE 7C", "Wednesday", "13:30", "16:30", "S304", "Software Project Management", "Qazi Muhammad Shaheer", ""),
    ("BSE 7C", "Thursday", "09:00", "10:30", "S313", "Data Science Fundamentals", "Sara Shafique", "01 Hr Class"),
    ("BSE 7C", "Thursday", "10:30", "12:00", "S313", "Software Project Management", "Qazi Muhammad Shaheer", "01 Hr Class"),
    ("BSE 7C", "Thursday", "12:00", "13:30", "S313", "Software Construction and Development", "Ayesha Amjid", "01 Hr Class"),
    ("BSE 7C", "Thursday", "13:30", "15:00", "S207", "Technical and Business Writing", "Muneeba Sehr (VF)", ""),
    ("BSE 7C", "Thursday", "15:00", "16:30", "S207", "Advanced Programming", "Amen Faridoon", "01 Hr Class"),

    # BSE 7R (Page 33)
    ("BSE 7R", "Monday", "16:30", "18:00", "S204", "Software Re-Engineering", "Nida Shafique", ""),
    ("BSE 7R", "Wednesday", "16:30", "18:00", "S203", "Software Re-Engineering", "Nida Shafique", ""),

    # BSE 8A (Page 34)
    ("BSE 8A", "Monday", "09:00", "10:30", "S107", "Machine Learning", "Dr. Waqas Jadoon", ""),
    ("BSE 8A", "Monday", "12:00", "13:30", "S107", "Introduction to Psychology", "Saba Rehman (VF)", ""),
    ("BSE 8A", "Monday", "13:30", "15:00", "S211", "Arabic", "Gulab Zar Khan (VF)", ""),
    ("BSE 8A", "Monday", "15:00", "16:30", "S206", "Applications of Information and Communication Technologies", "Waqar Khursheed", "01 Hr Class"),
    ("BSE 8A", "Monday", "16:30", "18:00", "S207", "Data Structures", "Waqar Khursheed", ""),
    ("BSE 8A", "Tuesday", "12:00", "15:00", "C108", "Game Development", "Dr. Syed Faraz Ahmad", "01 Hr Class"),
    ("BSE 8A", "Wednesday", "09:00", "10:30", "C211", "Business Process Engineering", "Mukhtiar Zamin", ""),
    ("BSE 8A", "Wednesday", "10:30", "12:00", "S211", "Machine Learning", "Dr. Waqas Jadoon", ""),
    ("BSE 8A", "Wednesday", "12:00", "13:30", "S205", "Information Security", "Dr. Mazhar Ali", ""),
    ("BSE 8A", "Wednesday", "16:30", "18:00", "S312", "Data Structures", "Waqar Khursheed", ""),
    ("BSE 8A", "Thursday", "09:00", "10:30", "C105", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 8A", "Thursday", "12:00", "13:30", "S311", "Introduction to Psychology", "Saba Rehman (VF)", ""),
    ("BSE 8A", "Thursday", "13:30", "15:00", "S303", "Game Development", "Dr. Syed Faraz Ahmad", ""),
    ("BSE 8A", "Thursday", "15:00", "16:30", "S313", "Arabic", "Gulab Zar Khan (VF)", ""),
    ("BSE 8A", "Friday", "09:00", "10:30", "C208", "Data Structures", "Humaira Jabeen", ""),
    ("BSE 8A", "Friday", "10:30", "12:00", "S207", "Applications of Information and Communication Technologies", "Waqar Khursheed", "01 Hr Class"),
    ("BSE 8A", "Friday", "12:00", "13:30", "S206", "Data Structures", "Waqar Khursheed", ""),
    ("BSE 8A", "Friday", "13:30", "16:30", "S102", "Applications of Information and Communication Technologies", "Waqar Khursheed", ""),
    ("BSE 8A", "Friday", "16:30", "18:00", "S312", "Data Structures", "Waqar Khursheed", ""),

    # BSE 8B (Page 35)
    ("BSE 8B", "Monday", "09:00", "10:30", "S211", "Business Process Engineering", "Fizza Semab Nazli", ""),
    ("BSE 8B", "Monday", "10:30", "12:00", "S203", "Information Security", "Muhammad Ahmed Mustafa", ""),
    ("BSE 8B", "Monday", "12:00", "13:30", "C106", "Machine Learning", "Dr. Zia ur Rehman", ""),
    ("BSE 8B", "Monday", "13:30", "15:00", "S103", "Introduction to Psychology", "Jawahir Tabassum (VF)", ""),
    ("BSE 8B", "Tuesday", "09:00", "10:30", "S107", "Information Security", "Muhammad Ahmed Mustafa", ""),
    ("BSE 8B", "Tuesday", "10:30", "12:00", "S107", "Introduction to Psychology", "Jawahir Tabassum (VF)", ""),
    ("BSE 8B", "Wednesday", "09:00", "10:30", "S101", "Business Process Engineering", "Fizza Semab Nazli", ""),
    ("BSE 8B", "Wednesday", "12:00", "13:30", "S101", "Machine Learning", "Dr. Zia ur Rehman", ""),

    # BSE 8C (Page 36)
    ("BSE 8C", "Tuesday", "12:00", "13:30", "S207", "Introduction to Psychology", "Mina Shah (VF)", ""),
    ("BSE 8C", "Tuesday", "13:30", "15:00", "S313", "Business Process Engineering", "Mukhtiar Zamin", ""),
    ("BSE 8C", "Tuesday", "15:00", "16:30", "S206", "Information Security", "Muhammad Ahmed Mustafa", ""),
    ("BSE 8C", "Wednesday", "10:30", "12:00", "S101", "Information Security", "Muhammad Ahmed Mustafa", ""),
    ("BSE 8C", "Wednesday", "12:00", "13:30", "C106", "Machine Learning", "Sara Shafique", ""),
    ("BSE 8C", "Thursday", "09:00", "10:30", "S205", "Introduction to Psychology", "Mina Shah (VF)", ""),
    ("BSE 8C", "Thursday", "10:30", "12:00", "S206", "Machine Learning", "Sara Shafique", ""),
    ("BSE 8C", "Thursday", "12:00", "13:30", "S107", "Business Process Engineering", "Mukhtiar Zamin", ""),

    # BSE 8R (Page 37)
    ("BSE 8R", "Wednesday", "15:00", "16:30", "S101", "Operations Research", "Muhammad Asif Rafique", ""),
    ("BSE 8R", "Wednesday", "16:30", "18:00", "S104", "Human Resource Management", "Abida Jadoon", ""),
    ("BSE 8R", "Thursday", "16:30", "18:00", "S205", "Human Resource Management", "Abida Jadoon", ""),
    ("BSE 8R", "Friday", "13:30", "15:00", "S211", "Operations Research", "Muhammad Asif Rafique", ""),

    # BSE 9A (Page 38)
    ("BSE 9A", "Monday", "09:00", "12:00", "C312", "Computer Networks", "Ayesha Irshad", ""),
    ("BSE 9A", "Tuesday", "12:00", "13:30", "C204", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 9A", "Thursday", "10:30", "12:00", "S203", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),

    # BSE 9B (Page 39) — empty timetable
    # BSE 9C (Page 40) — empty timetable

    # BSE 9R (Page 41)
    ("BSE 9R", "Thursday", "16:30", "18:00", "S207", "Formal Methods", "Amen Faridoon", ""),
    ("BSE 9R", "Friday", "16:30", "18:00", "S103", "Formal Methods", "Amen Faridoon", ""),

    # BSE 10A (Page 1) — Block C & Block S sessions (Digital Image Processing is in EE Block Z)
    ("BSE 10A", "Monday", "09:00", "12:00", "S208", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", ""),
    ("BSE 10A", "Monday", "13:30", "15:00", "S207", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 10A", "Monday", "15:00", "16:30", "S311", "Game Development", "Dr. Muhammad Ibtisam Gul", "01 Hr Class"),
    ("BSE 10A", "Tuesday", "09:00", "10:30", "C210", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 10A", "Tuesday", "10:30", "12:00", "C211", "Artificial Intelligence", "Ghanwa Batool", "01 Hr Class"),
    ("BSE 10A", "Tuesday", "15:00", "16:30", "C304", "Advanced Programming", "Amen Faridoon", ""),
    ("BSE 10A", "Tuesday", "16:30", "18:00", "S108", "Operating Systems", "Qazi Muhammad Shaheer", ""),
    ("BSE 10A", "Wednesday", "10:30", "12:00", "S205", "Artificial Intelligence", "Ghanwa Batool", "01 Hr Class"),
    ("BSE 10A", "Wednesday", "13:30", "16:30", "C106", "Applied Physics", "Dr. Shahid Khan", "01 Hr Class"),
    ("BSE 10A", "Thursday", "09:00", "12:00", "S304", "Artificial Intelligence", "Ghanwa Batool", ""),
    ("BSE 10A", "Thursday", "15:00", "16:30", "S207", "Advanced Programming", "Amen Faridoon", "01 Hr Class"),
    ("BSE 10A", "Thursday", "16:30", "18:00", "S103", "Operating Systems", "Qazi Muhammad Shaheer", "01 Hr Class"),
    ("BSE 10A", "Friday", "09:00", "12:00", "C206", "Applied Physics", "Dr. Shahid Khan", ""),
    ("BSE 10A", "Friday", "12:00", "13:30", "C203", "Computer Organization and Assembly Language", "Dr. Ahmad Saeed Khattak", "01 Hr Class"),
    ("BSE 10A", "Friday", "13:30", "16:30", "C312", "Computer Networks", "Ayesha Irshad", ""),
    ("BSE 10A", "Friday", "16:30", "18:00", "S102", "Operating Systems", "Qazi Muhammad Shaheer", ""),

    # BSE 10B (Page 2)
    ("BSE 10B", "Monday", "13:30", "16:30", "C205", "Applied Physics", "Saima Ali", "01 Hr Class"),
    ("BSE 10B", "Tuesday", "12:00", "13:30", "S103", "Computer Networks", "Muhammad Yasir", "01 Hr Class"),
    ("BSE 10B", "Wednesday", "13:30", "15:00", "C203", "Artificial Intelligence", "Areej Bashir", "01 Hr Class"),
    ("BSE 10B", "Thursday", "09:00", "10:30", "S105", "Artificial Intelligence", "Areej Bashir", "01 Hr Class"),
    ("BSE 10B", "Thursday", "13:30", "16:30", "C312", "Computer Networks", "Muhammad Yasir", ""),
    ("BSE 10B", "Friday", "09:00", "12:00", "C103", "Artificial Intelligence", "Areej Bashir", ""),
    ("BSE 10B", "Friday", "13:30", "16:30", "C206", "Applied Physics", "Saima Ali", ""),

    # BSE 10C (Page 3)
    ("BSE 10C", "Tuesday", "16:30", "18:00", "S203", "Computer Networks", "Riasat Khan (VF)", "01 Hr Class"),
    ("BSE 10C", "Wednesday", "16:30", "18:00", "S207", "Computer Networks", "Riasat Khan (VF)", "01 Hr Class"),
    ("BSE 10C", "Thursday", "16:30", "18:00", "S303", "Computer Networks", "Riasat Khan (VF)", ""),
    ("BSE 10C", "Friday", "16:30", "18:00", "S108", "Computer Networks", "Riasat Khan (VF)", ""),

    # BSE 10R (Page 4)
    ("BSE 10R", "Tuesday", "16:30", "18:00", "S105", "Programming Fundamentals", "Ahsan Khan Jadoon (VF)", ""),
    ("BSE 10R", "Wednesday", "16:30", "18:00", "S105", "Programming Fundamentals", "Ahsan Khan Jadoon (VF)", ""),
    ("BSE 10R", "Thursday", "16:30", "18:00", "S304", "Programming Fundamentals", "Ahsan Khan Jadoon (VF)", ""),
    ("BSE 10R", "Friday", "16:30", "18:00", "S208", "Programming Fundamentals", "Ahsan Khan Jadoon (VF)", ""),

    # BSE 11A (Page 5)
    ("BSE 11A", "Monday", "13:30", "15:00", "S207", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 11A", "Tuesday", "09:00", "10:30", "C210", "Computer Networks", "Ayesha Irshad", "01 Hr Class"),
    ("BSE 11A", "Friday", "13:30", "16:30", "C312", "Computer Networks", "Ayesha Irshad", ""),

    # BSE 12A (Page 6)
    ("BSE 12A", "Friday", "13:30", "16:30", "S203", "Professional Practices", "Muhammad Aftab", "01 Hr Class"),
]

PROGRAM_EMPTY_SECTIONS: dict[str, set[str]] = {
    "BSE": {"BSE 9B", "BSE 9C"},
}

PROGRAM_TIMETABLES: dict[str, list[TimetableEntry]] = {
    "BCS": BCS_TIMETABLE,
    "BSE": BSE_TIMETABLE,
}


def describe_room(code: str) -> dict[str, object]:
    block = code[0].upper()
    floor_digit = code[1] if len(code) > 1 and code[1].isdigit() else "1"
    meta = ROOM_CATALOG.get(code, {})
    return {
        "code": code,
        "block": block,
        "floor": floor_digit,
        "floorLabel": FLOOR_LABELS.get(floor_digit, f"Floor {floor_digit}xx"),
        "kind": meta.get("kind", "Classroom"),
        "label": meta.get("label", "Classroom"),
        "capacity": meta.get("capacity"),
    }


def to_minutes(hhmm: str) -> int:
    hours, minutes = hhmm.split(":")
    return int(hours) * 60 + int(minutes)


def _reservations_target() -> tuple[Path, bool]:
    if IS_VERCEL:
        return TMP_RESERVATIONS_PATH, False
    return LOCAL_RESERVATIONS_PATH, True


def load_reservations() -> tuple[list[dict[str, str]], bool]:
    target, persistent = _reservations_target()
    with RESERVATIONS_LOCK:
        if not target.is_file():
            return [], persistent
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return [item for item in raw if isinstance(item, dict)], persistent
        except (OSError, json.JSONDecodeError):
            pass
    return [], persistent


def save_reservations(items: list[dict[str, str]]) -> bool:
    target, persistent = _reservations_target()
    payload = json.dumps(items, ensure_ascii=False, indent=2)
    with RESERVATIONS_LOCK:
        try:
            target.write_text(payload, encoding="utf-8")
            return persistent
        except OSError:
            # Read-only filesystem fallback (e.g. serverless container)
            TMP_RESERVATIONS_PATH.write_text(payload, encoding="utf-8")
            return False


def known_room_codes() -> set[str]:
    codes = set(ROOM_CATALOG.keys())
    for entries in PROGRAM_TIMETABLES.values():
        for entry in entries:
            codes.add(entry[4])
    return codes


def is_room_scheduled(room: str, day_name: str, start: str, end: str) -> tuple[bool, dict[str, str] | None]:
    if day_name == "Sunday":
        return False, None
    s_min = to_minutes(start)
    e_min = to_minutes(end)
    for entries in PROGRAM_TIMETABLES.values():
        for section, entry_day, e_start, e_end, e_room, course, teacher, note in entries:
            if e_room == room and entry_day == day_name:
                if to_minutes(e_start) < e_min and to_minutes(e_end) > s_min:
                    return True, {
                        "section": section,
                        "course": course,
                        "teacher": teacher,
                        "start": e_start,
                        "end": e_end,
                        "note": note,
                    }
    return False, None


def create_reservation(data: dict[str, object]) -> tuple[int, dict[str, object]]:
    date_str = str(data.get("date", "")).strip()
    room = str(data.get("room", "")).strip().upper()
    start = str(data.get("start", "")).strip()
    end = str(data.get("end", "")).strip()
    teacher = str(data.get("teacher", "")).strip()
    section = str(data.get("section", "")).strip()
    purpose = str(data.get("purpose", "")).strip()

    try:
        dt = datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        return 400, {"error": "Invalid date. Use YYYY-MM-DD."}

    if room not in known_room_codes():
        return 400, {"error": f"Unknown room code: {room or '(empty)'}."}

    if (start, end) not in TIME_SLOTS:
        return 400, {"error": f"Invalid time slot: {start}-{end}."}

    if not teacher:
        return 400, {"error": "Please enter the teacher's name."}

    if len(teacher) > 80 or len(section) > 40 or len(purpose) > 120:
        return 400, {"error": "One of the fields is too long."}

    day_name = dt.strftime("%A")
    busy, conflict = is_room_scheduled(room, day_name, start, end)
    if busy and conflict:
        return 409, {
            "error": (
                f"{room} is already occupied by {conflict['section']} "
                f"({conflict['course']}) on {day_name} {start}-{end}."
            )
        }

    items, _ = load_reservations()
    for existing in items:
        if (
            existing.get("date") == date_str
            and existing.get("room") == room
            and existing.get("start") == start
            and existing.get("end") == end
        ):
            return 409, {
                "error": (
                    f"{room} is already reserved by {existing.get('teacher', 'another teacher')} "
                    f"for {date_str} ({start}-{end})."
                )
            }

    record = {
        "id": f"res_{uuid.uuid4().hex[:10]}",
        "date": date_str,
        "room": room,
        "start": start,
        "end": end,
        "teacher": teacher,
        "section": section,
        "purpose": purpose,
        "createdAt": datetime.now().isoformat(timespec="seconds"),
    }
    items.append(record)
    persistent = save_reservations(items)
    return 201, {"reservation": record, "reservations": items, "persistent": persistent}


def delete_reservation(res_id: str) -> tuple[int, dict[str, object]]:
    items, _ = load_reservations()
    remaining = [item for item in items if item.get("id") != res_id]
    if len(remaining) == len(items):
        return 404, {"error": "Reservation not found."}
    persistent = save_reservations(remaining)
    return 200, {"deleted": res_id, "reservations": remaining, "persistent": persistent}


def build_payload() -> dict[str, object]:
    all_entries: list[dict[str, str]] = []
    room_codes: set[str] = set(ROOM_CATALOG.keys())
    teacher_names: set[str] = set()
    program_summary: list[dict[str, object]] = []

    for program, entries in PROGRAM_TIMETABLES.items():
        sections = sorted({entry[0] for entry in entries} | PROGRAM_EMPTY_SECTIONS.get(program, set()))
        program_summary.append(
            {
                "program": program,
                "loaded": len(entries) > 0,
                "sectionCount": len(sections),
                "entryCount": len(entries),
                "sections": sections,
            }
        )
        for section, day, start, end, room, course, teacher, note in entries:
            room_codes.add(room)
            if teacher:
                teacher_names.add(teacher)
            all_entries.append(
                {
                    "program": program,
                    "section": section,
                    "day": day,
                    "start": start,
                    "end": end,
                    "room": room,
                    "course": course,
                    "teacher": teacher,
                    "note": note,
                }
            )

    rooms = [describe_room(code) for code in sorted(room_codes)]
    reservations, persistent = load_reservations()
    return {
        "slots": [{"start": s, "end": e, "label": f"{s} – {e}"} for s, e in TIME_SLOTS],
        "days": DAYS_OF_WEEK,
        "floors": FLOOR_LABELS,
        "programs": program_summary,
        "rooms": rooms,
        "teachers": sorted(teacher_names),
        "entries": all_entries,
        "reservations": reservations,
        "reservationsPersistent": persistent,
    }


PAGE_TEMPLATE = """<!doctype html>
<html lang="en" data-theme="light">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>C &amp; S Room Checker</title>
  <link rel="icon" type="image/png" href="/logo.png">
  <style>
    :root {
      color-scheme: light;
      --bg: #f4f6fa;
      --surface: #ffffff;
      --surface-2: #f0f3f9;
      --surface-hover: #e8eef8;
      --border: #dde3ee;
      --border-strong: #c6d0e1;
      --text: #162033;
      --muted: #5c6a82;
      --accent: #1d5bbf;
      --accent-hover: #164899;
      --accent-soft: #e7f0ff;
      --accent-text: #154596;
      --free-bg: #e7f7ee;
      --free-border: #a8e0bf;
      --free-text: #126b37;
      --free-dot: #19a452;
      --res-bg: #fff3e3;
      --res-border: #f5be7d;
      --res-text: #a64b04;
      --res-dot: #f97316;
      --res-btn: #ea580c;
      --res-btn-hover: #c2410c;
      --busy-bg: #fdf0f0;
      --busy-border: #f2c1c1;
      --busy-text: #9e2121;
      --busy-dot: #dc3838;
      --warn-bg: #fff8e7;
      --warn-border: #ebd193;
      --warn-text: #6b4f12;
      --shadow-sm: 0 2px 8px rgba(18, 32, 58, 0.05);
      --shadow-md: 0 10px 26px rgba(18, 32, 58, 0.09);
      --shadow-lg: 0 22px 50px rgba(12, 22, 42, 0.22);
      --mono: "Consolas", "SFMono-Regular", "JetBrains Mono", Menlo, monospace;
      --sans: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    }

    html[data-theme="dark"] {
      color-scheme: dark;
      --bg: #0f1522;
      --surface: #172033;
      --surface-2: #1f2b42;
      --surface-hover: #283653;
      --border: #2a3752;
      --border-strong: #394a6d;
      --text: #eaf0fb;
      --muted: #97a6c2;
      --accent: #4c8dff;
      --accent-hover: #6aa1ff;
      --accent-soft: #1e335c;
      --accent-text: #9dc2ff;
      --free-bg: #122d22;
      --free-border: #21573c;
      --free-text: #6ee7a0;
      --free-dot: #2fd071;
      --res-bg: #332010;
      --res-border: #734218;
      --res-text: #fdba74;
      --res-dot: #fb923c;
      --res-btn: #ea580c;
      --res-btn-hover: #f97316;
      --busy-bg: #2e191e;
      --busy-border: #5c2831;
      --busy-text: #fca5a5;
      --busy-dot: #f05252;
      --warn-bg: #2b2312;
      --warn-border: #59461e;
      --warn-text: #fcd98b;
      --shadow-sm: 0 2px 10px rgba(0, 0, 0, 0.25);
      --shadow-md: 0 12px 28px rgba(0, 0, 0, 0.38);
      --shadow-lg: 0 24px 60px rgba(0, 0, 0, 0.6);
    }

    * { box-sizing: border-box; }

    body {
      margin: 0;
      min-height: 100vh;
      font-family: var(--sans);
      color: var(--text);
      background: var(--bg);
      transition: background-color .22s ease, color .22s ease;
    }

    button, input {
      font: inherit;
      color: inherit;
    }

    button {
      cursor: pointer;
      border: 0;
      background: none;
      transition: transform .13s ease, background-color .16s ease, color .16s ease, border-color .16s ease, box-shadow .16s ease;
    }

    button:active { transform: scale(0.97); }
    button:focus-visible, input:focus-visible {
      outline: 2px solid var(--accent);
      outline-offset: 2px;
    }

    /* Top Bar */
    .topbar {
      position: sticky;
      top: 0;
      z-index: 30;
      background: var(--surface);
      border-bottom: 1px solid var(--border);
      backdrop-filter: blur(10px);
    }
    .topbar-inner {
      width: min(1240px, calc(100% - 28px));
      margin: 0 auto;
      padding: 13px 0;
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
    }
    .brand {
      display: flex;
      align-items: center;
      gap: 11px;
    }
    .brand-mark {
      width: 40px;
      height: 40px;
      border-radius: 10px;
      background: #ffffff;
      border: 1px solid var(--border);
      padding: 3px;
      display: grid;
      place-items: center;
      flex-shrink: 0;
      box-shadow: var(--shadow-sm);
    }
    .brand-mark img {
      width: 100%;
      height: 100%;
      object-fit: contain;
      display: block;
    }
    .brand h1 {
      margin: 0;
      font-size: 1.15rem;
      letter-spacing: -0.01em;
    }
    .brand p {
      margin: 1px 0 0;
      font-size: .8rem;
      color: var(--muted);
    }

    .topbar-right {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .clock-pill {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      padding: 6px 11px;
      border-radius: 8px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-family: var(--mono);
      font-size: .8rem;
      color: var(--muted);
    }
    .live-dot {
      width: 8px;
      height: 8px;
      border-radius: 50%;
      background: var(--muted);
      flex-shrink: 0;
    }
    .live-dot.on {
      background: var(--free-dot);
      animation: pulseDot 1.8s infinite;
    }
    @keyframes pulseDot {
      0%, 100% { box-shadow: 0 0 0 0 rgba(25, 164, 82, 0.55); }
      60% { box-shadow: 0 0 0 6px rgba(25, 164, 82, 0); }
    }

    .btn-now {
      display: inline-flex;
      align-items: center;
      gap: 7px;
      height: 35px;
      padding: 0 13px;
      border-radius: 8px;
      background: var(--accent);
      color: #fff;
      font-weight: 600;
      font-size: .85rem;
    }
    .btn-now:hover { background: var(--accent-hover); }
    .btn-now.active {
      box-shadow: 0 0 0 3px var(--accent-soft);
    }

    .btn-theme {
      height: 35px;
      padding: 0 11px;
      border-radius: 8px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      font-size: .84rem;
      font-weight: 600;
      color: var(--text);
    }
    .btn-theme:hover { background: var(--surface-hover); }

    /* Main Container */
    main {
      width: min(1240px, calc(100% - 28px));
      margin: 20px auto 56px;
    }

    /* Controls Panel */
    .controls-card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 16px 18px;
      box-shadow: var(--shadow-sm);
      display: flex;
      flex-direction: column;
      gap: 14px;
    }

    .control-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }

    .day-strip {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }

    .seg-group {
      display: inline-flex;
      flex-wrap: wrap;
      padding: 3px;
      border-radius: 10px;
      background: var(--surface-2);
      border: 1px solid var(--border);
      gap: 2px;
    }

    .seg-btn {
      height: 31px;
      padding: 0 11px;
      border-radius: 7px;
      font-size: .83rem;
      font-weight: 600;
      color: var(--muted);
    }
    .seg-btn:hover { color: var(--text); }
    .seg-btn.active {
      background: var(--surface);
      color: var(--text);
      box-shadow: 0 1px 4px rgba(0, 0, 0, 0.1);
    }

    .date-picker {
      height: 37px;
      padding: 0 10px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      font-size: .83rem;
      font-family: var(--mono);
      color: var(--text);
    }

    /* Slot Strip */
    .slot-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding-top: 12px;
      border-top: 1px solid var(--border);
    }
    .slot-list {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 6px;
    }
    .slot-tab {
      height: 34px;
      padding: 0 12px;
      border-radius: 8px;
      font-family: var(--mono);
      font-size: .81rem;
      font-weight: 600;
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--muted);
    }
    .slot-tab:hover {
      border-color: var(--border-strong);
      color: var(--text);
    }
    .slot-tab.active {
      background: var(--accent);
      border-color: var(--accent);
      color: #fff;
      box-shadow: 0 3px 10px rgba(29, 91, 191, 0.25);
    }
    .slot-tab.is-current:not(.active) {
      border-color: var(--free-dot);
      color: var(--free-text);
    }
    .slot-tab.more-toggle {
      font-family: var(--sans);
      border-style: dashed;
      font-size: .79rem;
    }
    .view-tab {
      height: 34px;
      padding: 0 13px;
      border-radius: 8px;
      font-size: .83rem;
      font-weight: 600;
      background: var(--surface-2);
      border: 1px solid var(--border);
      color: var(--muted);
    }
    .view-tab:hover { color: var(--text); }
    .view-tab.active {
      background: var(--text);
      border-color: var(--text);
      color: var(--surface);
    }

    /* Filter Bar */
    .filter-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 10px;
      padding-top: 12px;
      border-top: 1px solid var(--border);
    }
    .filter-item {
      display: flex;
      align-items: center;
      gap: 6px;
    }
    .filter-label {
      font-size: .76rem;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: .04em;
      color: var(--muted);
    }

    .search-box {
      position: relative;
      flex: 1 1 210px;
      min-width: 190px;
    }
    .search-box input {
      width: 100%;
      height: 37px;
      padding: 0 32px 0 11px;
      border-radius: 9px;
      border: 1px solid var(--border);
      background: var(--surface-2);
      font-size: .86rem;
      transition: border-color .15s ease, background-color .15s ease;
    }
    .search-box input:focus {
      background: var(--surface);
      border-color: var(--accent);
      outline: none;
    }
    .clear-search {
      position: absolute;
      right: 6px;
      top: 50%;
      transform: translateY(-50%);
      width: 24px;
      height: 24px;
      border-radius: 6px;
      font-size: 1rem;
      line-height: 1;
      color: var(--muted);
      display: none;
      place-items: center;
    }
    .clear-search.visible { display: grid; }
    .clear-search:hover { background: var(--surface-hover); color: var(--text); }

    .btn-reset {
      height: 35px;
      padding: 0 11px;
      border-radius: 8px;
      background: var(--warn-bg);
      border: 1px solid var(--warn-border);
      color: var(--warn-text);
      font-size: .81rem;
      font-weight: 600;
      display: none;
    }
    .btn-reset.visible { display: inline-flex; align-items: center; }

    /* Status / Context Banner */
    .banner {
      margin-top: 16px;
      padding: 13px 16px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--surface);
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      font-size: .88rem;
      animation: fadeSlide .22s ease both;
    }
    .banner.warn {
      background: var(--warn-bg);
      border-color: var(--warn-border);
      color: var(--warn-text);
    }
    .banner.live {
      background: var(--free-bg);
      border-color: var(--free-border);
      color: var(--free-text);
    }
    .banner-actions {
      display: flex;
      flex-wrap: wrap;
      gap: 8px;
    }
    .banner-btn {
      height: 31px;
      padding: 0 11px;
      border-radius: 7px;
      background: var(--surface);
      border: 1px solid var(--border-strong);
      color: var(--text);
      font-size: .81rem;
      font-weight: 600;
    }
    .banner-btn:hover { background: var(--surface-hover); }

    /* Summary Meter Bar */
    .summary-card {
      margin-top: 16px;
      padding: 14px 18px;
      border-radius: 12px;
      background: var(--surface);
      border: 1px solid var(--border);
      box-shadow: var(--shadow-sm);
    }
    .summary-top {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
    }
    .summary-heading {
      font-weight: 700;
      font-size: .98rem;
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .summary-sub {
      font-size: .82rem;
      font-weight: 500;
      color: var(--muted);
    }
    .counts {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .count-pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: .81rem;
      font-weight: 700;
    }
    .count-pill.free {
      background: var(--free-bg);
      color: var(--free-text);
      border: 1px solid var(--free-border);
    }
    .count-pill.res {
      background: var(--res-bg);
      color: var(--res-text);
      border: 1px solid var(--res-border);
    }
    .count-pill.busy {
      background: var(--busy-bg);
      color: var(--busy-text);
      border: 1px solid var(--busy-border);
    }
    .count-pill.neutral {
      background: var(--surface-2);
      color: var(--muted);
      border: 1px solid var(--border);
    }
    .meter-track {
      margin-top: 11px;
      height: 8px;
      border-radius: 999px;
      background: var(--surface-2);
      overflow: hidden;
      display: flex;
      gap: 2px;
    }
    .meter-fill {
      height: 100%;
      width: 0%;
      transition: width .45s cubic-bezier(0.22, 1, 0.36, 1);
    }
    .meter-fill.free { background: linear-gradient(90deg, #19a452, #34c76f); }
    .meter-fill.res { background: linear-gradient(90deg, #ea580c, #fb923c); }
    .meter-fill.busy { background: linear-gradient(90deg, #dc3838, #f87171); }

    [data-filter="status"] .seg-btn[data-val="FREE"].active {
      background: var(--free-bg);
      color: var(--free-text);
      box-shadow: inset 0 0 0 1px var(--free-border);
    }
    [data-filter="status"] .seg-btn[data-val="RESERVED"].active {
      background: var(--res-bg);
      color: var(--res-text);
      box-shadow: inset 0 0 0 1px var(--res-border);
    }
    [data-filter="status"] .seg-btn[data-val="BUSY"].active {
      background: var(--busy-bg);
      color: var(--busy-text);
      box-shadow: inset 0 0 0 1px var(--busy-border);
    }

    /* Floor Groups */
    .floor-group {
      margin-top: 22px;
      animation: fadeSlide .25s ease both;
    }
    .floor-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 10px;
      padding: 0 2px 6px;
      border-bottom: 1px solid var(--border);
    }
    .floor-title {
      margin: 0;
      font-size: .96rem;
      font-weight: 700;
      display: flex;
      align-items: center;
      gap: 8px;
    }
    .block-tag {
      padding: 2px 7px;
      border-radius: 5px;
      font-family: var(--mono);
      font-size: .77rem;
      background: var(--accent-soft);
      color: var(--accent-text);
    }
    .floor-stat {
      font-size: .81rem;
      color: var(--muted);
      font-weight: 600;
    }

    /* Room Cards */
    .room-grid {
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(265px, 1fr));
      gap: 12px;
    }
    .room-card {
      text-align: left;
      padding: 14px 15px;
      border-radius: 12px;
      border: 1px solid var(--border);
      background: var(--surface);
      box-shadow: var(--shadow-sm);
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      gap: 10px;
      cursor: pointer;
      position: relative;
      overflow: hidden;
      animation: cardPop .28s cubic-bezier(0.2, 0.9, 0.3, 1) both;
      animation-delay: calc(var(--i, 0) * 18ms);
      transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease;
    }
    .room-card:hover {
      transform: translateY(-3px);
      box-shadow: var(--shadow-md);
      border-color: var(--border-strong);
    }
    .room-card.is-free:hover { border-color: var(--free-dot); }
    .room-card.is-reserved { border-color: var(--res-border); }
    .room-card.is-reserved:hover { border-color: var(--res-dot); }
    .room-card.is-busy:hover { border-color: var(--busy-dot); }

    @keyframes cardPop {
      from { opacity: 0; transform: translateY(10px) scale(0.985); }
      to { opacity: 1; transform: translateY(0) scale(1); }
    }
    @keyframes fadeSlide {
      from { opacity: 0; transform: translateY(6px); }
      to { opacity: 1; transform: translateY(0); }
    }

    .card-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 8px;
    }
    .room-code {
      font-family: var(--mono);
      font-size: 1.12rem;
      font-weight: 700;
      letter-spacing: -0.02em;
    }
    .room-sub {
      font-size: .79rem;
      color: var(--muted);
      margin-top: 2px;
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 3px 9px;
      border-radius: 999px;
      font-size: .74rem;
      font-weight: 700;
      white-space: nowrap;
    }
    .badge-dot {
      width: 6px;
      height: 6px;
      border-radius: 50%;
    }
    .badge.free {
      background: var(--free-bg);
      color: var(--free-text);
      border: 1px solid var(--free-border);
    }
    .badge.free .badge-dot { background: var(--free-dot); }
    .badge.res {
      background: var(--res-bg);
      color: var(--res-text);
      border: 1px solid var(--res-border);
    }
    .badge.res .badge-dot { background: var(--res-dot); }
    .badge.busy {
      background: var(--busy-bg);
      color: var(--busy-text);
      border: 1px solid var(--busy-border);
    }
    .badge.busy .badge-dot { background: var(--busy-dot); }

    .free-info {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding-top: 8px;
      border-top: 1px dashed var(--border);
      font-size: .82rem;
      color: var(--free-text);
      font-weight: 600;
    }
    .card-book-btn {
      padding: 4px 10px;
      border-radius: 7px;
      background: var(--res-bg);
      border: 1px solid var(--res-border);
      color: var(--res-text);
      font-size: .75rem;
      font-weight: 700;
      white-space: nowrap;
    }
    .card-book-btn:hover {
      background: var(--res-btn);
      border-color: var(--res-btn);
      color: #fff;
    }
    .res-info {
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--res-bg);
      border: 1px solid var(--res-border);
      font-size: .82rem;
      line-height: 1.38;
    }
    .res-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      font-weight: 700;
      color: var(--res-text);
      font-size: .79rem;
    }
    .res-teacher {
      font-weight: 700;
      color: var(--text);
      margin-top: 2px;
    }
    .res-note {
      color: var(--muted);
      font-size: .77rem;
      margin-top: 1px;
    }
    .card-cancel-btn {
      padding: 2px 7px;
      border-radius: 5px;
      background: var(--surface);
      border: 1px solid var(--res-border);
      color: var(--res-text);
      font-size: .71rem;
      font-weight: 700;
    }
    .card-cancel-btn:hover {
      background: var(--busy-dot);
      border-color: var(--busy-dot);
      color: #fff;
    }
    .tap-hint {
      font-size: .74rem;
      color: var(--muted);
      font-weight: 500;
    }

    .busy-info {
      padding: 8px 10px;
      border-radius: 8px;
      background: var(--busy-bg);
      border: 1px solid var(--busy-border);
      font-size: .82rem;
      line-height: 1.38;
    }
    .busy-info + .busy-info { margin-top: 5px; }
    .busy-top {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 6px;
      font-weight: 700;
      color: var(--busy-text);
      font-size: .79rem;
    }
    .tag-1h {
      padding: 1px 6px;
      border-radius: 4px;
      background: var(--surface);
      border: 1px solid var(--busy-border);
      color: var(--busy-text);
      font-family: var(--mono);
      font-size: .7rem;
      font-weight: 700;
    }
    .busy-course {
      font-weight: 600;
      color: var(--text);
      margin-top: 2px;
    }
    .busy-teacher {
      color: var(--muted);
      font-size: .77rem;
      margin-top: 1px;
    }

    /* Full Day Grid Table */
    .grid-wrap {
      overflow-x: auto;
      border: 1px solid var(--border);
      border-radius: 12px;
      background: var(--surface);
      box-shadow: var(--shadow-sm);
    }
    table.day-grid {
      width: 100%;
      border-collapse: collapse;
      min-width: 840px;
      font-size: .81rem;
    }
    .day-grid th, .day-grid td {
      padding: 9px 10px;
      border-bottom: 1px solid var(--border);
      border-right: 1px solid var(--border);
      vertical-align: top;
      text-align: left;
    }
    .day-grid th:last-child, .day-grid td:last-child { border-right: 0; }
    .day-grid tr:last-child td { border-bottom: 0; }
    .day-grid thead th {
      background: var(--surface-2);
      font-family: var(--mono);
      font-size: .78rem;
      font-weight: 700;
      color: var(--muted);
      white-space: nowrap;
    }
    .day-grid thead th.current-col {
      color: var(--free-text);
      background: var(--free-bg);
    }
    .day-grid tbody tr {
      cursor: pointer;
      transition: background-color .14s ease;
    }
    .day-grid tbody tr:hover td {
      background: var(--surface-hover);
    }
    .day-grid td.room-cell {
      width: 165px;
      min-width: 155px;
      background: var(--surface-2);
    }
    .room-cell-code {
      font-family: var(--mono);
      font-weight: 700;
      font-size: .94rem;
    }
    .room-cell-meta {
      font-size: .74rem;
      color: var(--muted);
      margin-top: 2px;
    }

    .grid-free {
      display: inline-block;
      padding: 3px 8px;
      border-radius: 6px;
      background: var(--free-bg);
      border: 1px solid var(--free-border);
      color: var(--free-text);
      font-weight: 700;
      font-size: .75rem;
    }
    .grid-reserved {
      padding: 6px 8px;
      border-radius: 7px;
      background: var(--res-bg);
      border: 1px solid var(--res-border);
      line-height: 1.32;
    }
    .grid-res-tag {
      font-weight: 700;
      color: var(--res-text);
      font-size: .74rem;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
    }
    .grid-busy {
      padding: 6px 8px;
      border-radius: 7px;
      background: var(--busy-bg);
      border: 1px solid var(--busy-border);
      line-height: 1.32;
    }
    .grid-busy + .grid-busy { margin-top: 4px; }
    .grid-sec {
      font-weight: 700;
      color: var(--busy-text);
      font-size: .76rem;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 4px;
    }
    .grid-course { font-weight: 600; color: var(--text); margin-top: 2px; font-size: .78rem; }
    .grid-teacher { color: var(--muted); font-size: .73rem; margin-top: 1px; }

    .dimmed {
      opacity: 0.28;
      filter: grayscale(0.4);
      transition: opacity .18s ease;
    }
    tr:hover .dimmed { opacity: 0.65; }
    .matched-ring {
      box-shadow: 0 0 0 2px var(--accent);
    }

    /* Empty / Smart Helper State */
    .empty-state {
      margin-top: 18px;
      padding: 26px 22px;
      border-radius: 13px;
      border: 1px dashed var(--border-strong);
      background: var(--surface);
      text-align: center;
      animation: fadeSlide .22s ease both;
    }
    .empty-state h3 { margin: 0 0 6px; font-size: 1.02rem; }
    .empty-state p { margin: 0 auto 14px; max-width: 520px; color: var(--muted); font-size: .88rem; line-height: 1.5; }
    .helper-chips {
      display: flex;
      flex-wrap: wrap;
      justify-content: center;
      gap: 8px;
    }
    .helper-chip {
      height: 33px;
      padding: 0 12px;
      border-radius: 8px;
      background: var(--accent-soft);
      color: var(--accent-text);
      font-size: .82rem;
      font-weight: 600;
    }
    .helper-chip:hover {
      background: var(--accent);
      color: #fff;
    }

    /* Room Detail Modal */
    .modal-backdrop {
      position: fixed;
      inset: 0;
      z-index: 60;
      background: rgba(10, 16, 28, 0.52);
      backdrop-filter: blur(4px);
      display: none;
      align-items: center;
      justify-content: center;
      padding: 16px;
      animation: fadeOnly .18s ease both;
    }
    .modal-backdrop.open { display: flex; }
    @keyframes fadeOnly { from { opacity: 0; } to { opacity: 1; } }

    .modal {
      width: min(560px, 100%);
      max-height: min(86vh, 720px);
      overflow-y: auto;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 16px;
      padding: 20px;
      box-shadow: var(--shadow-lg);
      animation: modalPop .22s cubic-bezier(0.2, 0.9, 0.3, 1) both;
    }
    @keyframes modalPop {
      from { opacity: 0; transform: translateY(14px) scale(0.96); }
      to { opacity: 1; transform: translateY(0) scale(1); }
    }
    .modal-head {
      display: flex;
      align-items: flex-start;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 14px;
    }
    .modal-title {
      margin: 0;
      font-family: var(--mono);
      font-size: 1.35rem;
    }
    .modal-sub {
      margin: 3px 0 0;
      font-size: .84rem;
      color: var(--muted);
    }
    .modal-close {
      width: 32px;
      height: 32px;
      border-radius: 8px;
      background: var(--surface-2);
      font-size: 1.15rem;
      display: grid;
      place-items: center;
      color: var(--muted);
    }
    .modal-close:hover { background: var(--surface-hover); color: var(--text); }

    .modal-days {
      display: flex;
      flex-wrap: wrap;
      gap: 5px;
      margin-bottom: 14px;
    }
    .timeline {
      display: flex;
      flex-direction: column;
      gap: 8px;
    }
    .tl-row {
      display: grid;
      grid-template-columns: 108px 1fr;
      gap: 10px;
      align-items: center;
      padding: 9px 11px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface-2);
    }
    .tl-row.selected-slot {
      border-color: var(--accent);
      box-shadow: 0 0 0 2px var(--accent-soft);
    }
    .tl-time {
      font-family: var(--mono);
      font-size: .8rem;
      font-weight: 700;
      color: var(--muted);
    }
    .tl-free {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
      color: var(--free-text);
      font-weight: 700;
      font-size: .84rem;
    }
    .tl-row.is-reserved {
      background: var(--res-bg);
      border-color: var(--res-border);
    }
    .tl-row.is-reserved .tl-time {
      color: var(--res-text);
    }
    .tl-res-box {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .tl-res-head {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .res-badge-inline {
      display: inline-flex;
      align-items: center;
      gap: 5px;
      padding: 2px 8px;
      border-radius: 999px;
      background: var(--surface);
      border: 1px solid var(--res-border);
      color: var(--res-text);
      font-size: .73rem;
      font-weight: 700;
    }
    .book-form {
      margin-top: 8px;
      padding: 11px;
      border-radius: 9px;
      background: var(--res-bg);
      border: 1px solid var(--res-border);
      display: grid;
      gap: 8px;
      animation: fadeSlide .18s ease both;
    }
    .book-form-grid {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
    }
    .book-input {
      width: 100%;
      height: 35px;
      padding: 0 10px;
      border-radius: 7px;
      border: 1px solid var(--res-border);
      background: var(--surface);
      font-size: .84rem;
      color: var(--text);
    }
    .book-input:focus {
      outline: 2px solid var(--res-dot);
      outline-offset: 1px;
    }
    .book-form-actions {
      display: flex;
      align-items: center;
      gap: 8px;
      flex-wrap: wrap;
    }
    .btn-book-confirm {
      height: 34px;
      padding: 0 13px;
      border-radius: 7px;
      background: var(--res-btn);
      color: #fff;
      font-size: .82rem;
      font-weight: 700;
    }
    .btn-book-confirm:hover { background: var(--res-btn-hover); }
    .btn-book-confirm:disabled { opacity: 0.6; cursor: wait; }
    .btn-book-cancel {
      height: 34px;
      padding: 0 11px;
      border-radius: 7px;
      background: var(--surface);
      border: 1px solid var(--border-strong);
      color: var(--muted);
      font-size: .82rem;
      font-weight: 600;
    }
    .btn-book-cancel:hover { color: var(--text); }
    .book-error {
      font-size: .79rem;
      font-weight: 600;
      color: var(--busy-text);
    }
    .modal-date-note {
      font-size: .78rem;
      color: var(--muted);
      margin: -6px 0 12px;
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      flex-wrap: wrap;
    }
    .toast {
      position: fixed;
      right: 18px;
      bottom: 18px;
      z-index: 80;
      max-width: min(380px, calc(100% - 36px));
      padding: 11px 15px;
      border-radius: 10px;
      font-size: .86rem;
      font-weight: 600;
      box-shadow: var(--shadow-lg);
      border: 1px solid var(--res-border);
      background: var(--surface);
      color: var(--text);
      display: flex;
      align-items: center;
      gap: 9px;
      opacity: 0;
      transform: translateY(14px);
      pointer-events: none;
      transition: opacity .22s ease, transform .22s cubic-bezier(0.2, 0.9, 0.3, 1);
    }
    .toast.show {
      opacity: 1;
      transform: translateY(0);
    }
    .toast-dot {
      width: 9px;
      height: 9px;
      border-radius: 50%;
      background: var(--res-dot);
      flex-shrink: 0;
    }
    .toast.free .toast-dot { background: var(--free-dot); }
    .toast.busy .toast-dot { background: var(--busy-dot); }
    @media (max-width: 520px) {
      .book-form-grid { grid-template-columns: 1fr; }
    }
    .tl-busy {
      display: flex;
      flex-direction: column;
      gap: 4px;
    }
    .tl-sec-row {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      gap: 5px;
    }
    .sec-jump {
      padding: 2px 7px;
      border-radius: 5px;
      background: var(--busy-bg);
      border: 1px solid var(--busy-border);
      color: var(--busy-text);
      font-size: .75rem;
      font-weight: 700;
    }
    .sec-jump:hover {
      background: var(--busy-dot);
      color: #fff;
    }

    footer {
      margin-top: 34px;
      text-align: center;
      font-size: .79rem;
      color: var(--muted);
    }

    @media (max-width: 720px) {
      .controls-card { padding: 13px; }
      .tl-row { grid-template-columns: 1fr; gap: 4px; }
      .filter-item { width: 100%; justify-content: space-between; }
    }

    @media (prefers-reduced-motion: reduce) {
      *, *::before, *::after {
        animation-duration: 0.01ms !important;
        transition-duration: 0.01ms !important;
      }
    }
  </style>
</head>
<body>
  <header class="topbar">
    <div class="topbar-inner">
      <div class="brand">
        <div class="brand-mark">
          <img src="/logo.png" alt="COMSATS University logo">
        </div>
        <div>
          <h1>C &amp; S Room Checker</h1>
          <p>Free classrooms &amp; labs · BCS + BSE timetables</p>
        </div>
      </div>
      <div class="topbar-right">
        <div class="clock-pill" title="Current campus time">
          <span class="live-dot" id="live-dot"></span>
          <time id="clock-text">--:--</time>
        </div>
        <button type="button" class="btn-now" id="btn-now">Right Now</button>
        <button type="button" class="btn-theme" id="btn-theme" aria-label="Toggle dark mode">Dark</button>
      </div>
    </div>
  </header>

  <main>
    <section class="controls-card" aria-label="Room filters">
      <!-- Row 1: Weekday buttons + Date picker -->
      <div class="control-row">
        <div class="day-strip">
          <div class="seg-group" id="day-buttons" role="group" aria-label="Day of week"></div>
          <input type="date" class="date-picker" id="date-input" aria-label="Pick a date">
        </div>
        <button type="button" class="view-tab" id="grid-toggle">Full Day Grid</button>
      </div>

      <!-- Row 2: Time Slots -->
      <div class="slot-row">
        <div class="slot-list" id="slot-buttons" role="group" aria-label="Time slots"></div>
      </div>

      <!-- Row 3: Segmented Filters + Search -->
      <div class="filter-row">
        <div class="filter-item">
          <span class="filter-label">Block</span>
          <div class="seg-group" data-filter="block">
            <button type="button" class="seg-btn active" data-val="ALL">All</button>
            <button type="button" class="seg-btn" data-val="C">C</button>
            <button type="button" class="seg-btn" data-val="S">S</button>
          </div>
        </div>

        <div class="filter-item">
          <span class="filter-label">Floor</span>
          <div class="seg-group" data-filter="floor">
            <button type="button" class="seg-btn active" data-val="ALL">All</button>
            <button type="button" class="seg-btn" data-val="1">Ground 1xx</button>
            <button type="button" class="seg-btn" data-val="2">1st 2xx</button>
            <button type="button" class="seg-btn" data-val="3">2nd 3xx</button>
          </div>
        </div>

        <div class="filter-item">
          <span class="filter-label">Type</span>
          <div class="seg-group" data-filter="kind">
            <button type="button" class="seg-btn active" data-val="ALL">All</button>
            <button type="button" class="seg-btn" data-val="Classroom">Rooms</button>
            <button type="button" class="seg-btn" data-val="Lab">Labs</button>
          </div>
        </div>

        <div class="filter-item">
          <span class="filter-label">Show</span>
          <div class="seg-group" data-filter="status">
            <button type="button" class="seg-btn active" data-val="ALL">All</button>
            <button type="button" class="seg-btn" data-val="FREE">Free</button>
            <button type="button" class="seg-btn" data-val="RESERVED">Reserved</button>
            <button type="button" class="seg-btn" data-val="BUSY">In Use</button>
          </div>
        </div>

        <div class="search-box">
          <input type="text" id="search-input" placeholder="Search S202, Lab 01, BCS 5A, teacher..." autocomplete="off">
          <button type="button" class="clear-search" id="clear-search" aria-label="Clear search">&times;</button>
        </div>

        <button type="button" class="btn-reset" id="btn-reset">Reset</button>
      </div>
    </section>

    <div id="banner-area"></div>
    <div id="summary-area"></div>
    <div id="results-area"></div>

    <footer>
      1xx = Ground Floor &middot; 2xx = 1st Floor &middot; 3xx = 2nd Floor &middot; Click any room to see its full week schedule
    </footer>
  </main>

  <!-- Room Full-Day / Week Schedule Modal -->
  <div class="modal-backdrop" id="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="modal-room-code">
    <div class="modal" id="modal-box">
      <div class="modal-head">
        <div>
          <h2 class="modal-title" id="modal-room-code">S202</h2>
          <p class="modal-sub" id="modal-room-meta"></p>
        </div>
        <button type="button" class="modal-close" id="modal-close" aria-label="Close">&times;</button>
      </div>
      <div class="seg-group modal-days" id="modal-days"></div>
      <div class="modal-date-note" id="modal-date-note"></div>
      <div class="timeline" id="modal-timeline"></div>
    </div>
  </div>

  <datalist id="teacher-options"></datalist>
  <div class="toast" id="toast" role="status" aria-live="polite">
    <span class="toast-dot"></span>
    <span id="toast-text"></span>
  </div>

  <script id="timetable-data" type="application/json">__PAYLOAD_JSON__</script>
  <script>
    const DATA = JSON.parse(document.getElementById("timetable-data").textContent);
    const SHORT_DAYS = [
      { full: "Monday", short: "Mon", jsDay: 1 },
      { full: "Tuesday", short: "Tue", jsDay: 2 },
      { full: "Wednesday", short: "Wed", jsDay: 3 },
      { full: "Thursday", short: "Thu", jsDay: 4 },
      { full: "Friday", short: "Fri", jsDay: 5 },
      { full: "Saturday", short: "Sat", jsDay: 6 }
    ];

    function toMin(hhmm) {
      const [h, m] = hhmm.split(":").map(Number);
      return h * 60 + m;
    }

    function toYMD(d) {
      return [
        d.getFullYear(),
        String(d.getMonth() + 1).padStart(2, "0"),
        String(d.getDate()).padStart(2, "0")
      ].join("-");
    }

    function parseYMD(ymd) {
      const [y, m, d] = ymd.split("-").map(Number);
      return new Date(y, m - 1, d);
    }

    function getDayName(ymd) {
      return new Intl.DateTimeFormat("en-US", { weekday: "long" }).format(parseYMD(ymd));
    }

    function formatPrettyDate(ymd) {
      return new Intl.DateTimeFormat(undefined, {
        weekday: "long",
        month: "short",
        day: "numeric"
      }).format(parseYMD(ymd));
    }

    function currentCampusSlotIndex(now = new Date()) {
      const mins = now.getHours() * 60 + now.getMinutes();
      for (let i = 0; i < DATA.slots.length; i++) {
        if (mins >= toMin(DATA.slots[i].start) && mins < toMin(DATA.slots[i].end)) {
          return i;
        }
      }
      return -1;
    }

    function nextWeekdayYMD(fromDate = new Date()) {
      const d = new Date(fromDate.getFullYear(), fromDate.getMonth(), fromDate.getDate() + 1);
      while (d.getDay() === 0 || d.getDay() === 6) {
        d.setDate(d.getDate() + 1);
      }
      return toYMD(d);
    }

    // App State
    const initNow = new Date();
    const initSlot = currentCampusSlotIndex(initNow);
    const state = {
      ymd: toYMD(initNow),
      view: "slot",          // "slot" | "grid"
      slotIdx: initSlot >= 0 && initSlot < 6 ? initSlot : 0,
      liveMode: null,        // null | "active" | "after" | "before"
      showEvening: initSlot >= 6,
      block: "ALL",
      floor: "ALL",
      kind: "ALL",
      status: "ALL",
      query: "",
      modalRoom: null,
      modalDay: "Monday",
      modalYmd: toYMD(initNow),
      bookingSlotKey: null,
      reservations: Array.isArray(DATA.reservations) ? DATA.reservations.slice() : [],
      reservationsPersistent: Boolean(DATA.reservationsPersistent)
    };

    const RES_STORAGE_KEY = "cs_room_checker_reservations_v1";
    function readLocalReservations() {
      try {
        const raw = localStorage.getItem(RES_STORAGE_KEY);
        const parsed = raw ? JSON.parse(raw) : [];
        return Array.isArray(parsed) ? parsed : [];
      } catch (_) {
        return [];
      }
    }
    function writeLocalReservations(list) {
      try {
        localStorage.setItem(RES_STORAGE_KEY, JSON.stringify(list));
      } catch (_) {}
    }
    if (state.reservationsPersistent) {
      writeLocalReservations(state.reservations);
    } else {
      // On ephemeral hosts (like Vercel serverless /tmp), merge browser-saved bookings
      const byId = new Map();
      for (const r of state.reservations) byId.set(r.id, r);
      for (const r of readLocalReservations()) {
        if (!byId.has(r.id)) byId.set(r.id, r);
      }
      state.reservations = Array.from(byId.values());
      writeLocalReservations(state.reservations);
    }

    // Populate teacher autocomplete options from the BCS + BSE timetable
    const teacherOptionsEl = document.getElementById("teacher-options");
    for (const name of (DATA.teachers || [])) {
      const opt = document.createElement("option");
      opt.value = name;
      teacherOptionsEl.appendChild(opt);
    }

    // Toast Notification
    const toastEl = document.getElementById("toast");
    const toastTextEl = document.getElementById("toast-text");
    let toastTimer = null;
    function showToast(msg, tone = "res") {
      toastTextEl.textContent = msg;
      toastEl.className = "toast show " + tone;
      if (toastTimer) window.clearTimeout(toastTimer);
      toastTimer = window.setTimeout(() => {
        toastEl.classList.remove("show");
      }, 3200);
    }

    function dateForWeekday(baseYmd, targetJsDay) {
      const cur = parseYMD(baseYmd);
      const curDay = cur.getDay();
      const mondayOffset = curDay === 0 ? -6 : 1 - curDay;
      const target = new Date(cur.getFullYear(), cur.getMonth(), cur.getDate() + mondayOffset + (targetJsDay - 1));
      return toYMD(target);
    }

    function reservationForRoomSlot(roomCode, ymd, slotStart, slotEnd) {
      return state.reservations.find((r) =>
        r.date === ymd &&
        r.room === roomCode &&
        r.start === slotStart &&
        r.end === slotEnd
      ) || null;
    }

    function reservationMatchesText(res, q) {
      if (!res) return false;
      const hay = `reserved booked ${res.teacher} ${res.section || ""} ${res.purpose || ""} ${res.room}`.toLowerCase();
      return hay.includes(q);
    }

    async function apiCreateReservation(payload) {
      const resp = await fetch("/api/reservations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) {
        throw new Error(data.error || "Could not reserve this room.");
      }
      if (data.persistent && Array.isArray(data.reservations)) {
        state.reservations = data.reservations;
      } else if (data.reservation) {
        state.reservations = state.reservations.filter((r) =>
          !(r.date === data.reservation.date && r.room === data.reservation.room &&
            r.start === data.reservation.start && r.end === data.reservation.end)
        );
        state.reservations.push(data.reservation);
      }
      writeLocalReservations(state.reservations);
      return data.reservation;
    }

    async function apiCancelReservation(resId) {
      const resp = await fetch(`/api/reservations/${encodeURIComponent(resId)}`, {
        method: "DELETE"
      });
      const data = await resp.json().catch(() => ({}));
      if (resp.ok && data.persistent && Array.isArray(data.reservations)) {
        state.reservations = data.reservations;
      } else if (resp.ok || resp.status === 404) {
        // Also clear browser-only fallback record if serverless /tmp recycled
        state.reservations = state.reservations.filter((r) => r.id !== resId);
      } else {
        throw new Error(data.error || "Could not cancel reservation.");
      }
      writeLocalReservations(state.reservations);
    }

    // Theme Setup
    const themeBtn = document.getElementById("btn-theme");
    function applyTheme(theme) {
      document.documentElement.setAttribute("data-theme", theme);
      themeBtn.textContent = theme === "dark" ? "Light" : "Dark";
      try { localStorage.setItem("room_checker_theme", theme); } catch (_) {}
    }
    const savedTheme = (() => {
      try { return localStorage.getItem("room_checker_theme"); } catch (_) { return null; }
    })();
    if (savedTheme === "dark" || savedTheme === "light") {
      applyTheme(savedTheme);
    }
    themeBtn.addEventListener("click", () => {
      const cur = document.documentElement.getAttribute("data-theme");
      applyTheme(cur === "dark" ? "light" : "dark");
    });

    // Live Clock
    const clockText = document.getElementById("clock-text");
    const liveDot = document.getElementById("live-dot");
    function tickClock() {
      const now = new Date();
      const dayShort = new Intl.DateTimeFormat("en-US", { weekday: "short" }).format(now);
      const timeStr = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(now);
      clockText.textContent = `${dayShort} ${timeStr}`;
      const activeIdx = currentCampusSlotIndex(now);
      const isCampusOpen = now.getDay() !== 0 && activeIdx >= 0 && activeIdx < 6;
      liveDot.classList.toggle("on", isCampusOpen);
    }
    tickClock();
    window.setInterval(tickClock, 15000);

    // Pre-index sessions by (room, day)
    function sessionsForRoomSlot(roomCode, dayName, slotStart, slotEnd) {
      if (dayName === "Sunday") return [];
      const sMin = toMin(slotStart);
      const eMin = toMin(slotEnd);
      const matches = DATA.entries.filter((e) =>
        e.room === roomCode &&
        e.day === dayName &&
        toMin(e.start) < eMin &&
        toMin(e.end) > sMin
      );
      const grouped = new Map();
      for (const m of matches) {
        const key = `${m.course}||${m.teacher}||${m.start}||${m.end}||${m.note}`;
        if (!grouped.has(key)) {
          grouped.set(key, { ...m, sections: [m.section] });
        } else if (!grouped.get(key).sections.includes(m.section)) {
          grouped.get(key).sections.push(m.section);
        }
      }
      return Array.from(grouped.values());
    }

    function roomMatchesText(room, q) {
      const hay = `${room.code} ${room.block} block ${room.floorLabel} ${room.kind} ${room.label}`.toLowerCase();
      return hay.includes(q);
    }

    function sessionMatchesText(s, q) {
      const secs = s.sections ? s.sections.join(" ") : (s.section || "");
      const hay = `${secs} ${s.course} ${s.teacher} ${s.note} ${s.room}`.toLowerCase();
      return hay.includes(q);
    }

    function freeUntilText(roomCode, dayName, ymd, fromIdx) {
      if (dayName === "Sunday") return "Open all day";
      for (let i = fromIdx + 1; i < 6; i++) {
        const st = DATA.slots[i];
        if (sessionsForRoomSlot(roomCode, dayName, st.start, st.end).length > 0) {
          return `Open until ${st.start}`;
        }
        if (reservationForRoomSlot(roomCode, ymd, st.start, st.end)) {
          return `Reserved at ${st.start}`;
        }
      }
      return "Open rest of the day";
    }

    // Controls Wiring
    const dateInput = document.getElementById("date-input");
    const dayButtonsEl = document.getElementById("day-buttons");
    const slotButtonsEl = document.getElementById("slot-buttons");
    const gridToggleBtn = document.getElementById("grid-toggle");
    const searchInput = document.getElementById("search-input");
    const clearSearchBtn = document.getElementById("clear-search");
    const resetBtn = document.getElementById("btn-reset");
    const nowBtn = document.getElementById("btn-now");
    const bannerArea = document.getElementById("banner-area");
    const summaryArea = document.getElementById("summary-area");
    const resultsArea = document.getElementById("results-area");

    dateInput.value = state.ymd;
    dateInput.addEventListener("change", () => {
      if (!dateInput.value) return;
      state.ymd = dateInput.value;
      state.liveMode = null;
      render();
    });

    gridToggleBtn.addEventListener("click", () => {
      state.view = state.view === "grid" ? "slot" : "grid";
      if (state.view === "grid" && state.liveMode === "after") {
        state.liveMode = null;
      }
      render();
    });

    document.querySelectorAll("[data-filter]").forEach((group) => {
      const filterKey = group.getAttribute("data-filter");
      group.querySelectorAll(".seg-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          state[filterKey] = btn.getAttribute("data-val");
          render();
        });
      });
    });

    searchInput.addEventListener("input", () => {
      state.query = searchInput.value.trim();
      clearSearchBtn.classList.toggle("visible", state.query.length > 0);
      render();
    });

    clearSearchBtn.addEventListener("click", () => {
      searchInput.value = "";
      state.query = "";
      clearSearchBtn.classList.remove("visible");
      searchInput.focus();
      render();
    });

    resetBtn.addEventListener("click", () => {
      state.block = "ALL";
      state.floor = "ALL";
      state.kind = "ALL";
      state.status = "ALL";
      state.query = "";
      state.liveMode = null;
      searchInput.value = "";
      clearSearchBtn.classList.remove("visible");
      render();
    });

    nowBtn.addEventListener("click", () => {
      const now = new Date();
      state.ymd = toYMD(now);
      dateInput.value = state.ymd;
      state.view = "slot";

      const mins = now.getHours() * 60 + now.getMinutes();
      const idx = currentCampusSlotIndex(now);
      if (now.getDay() === 0) {
        state.liveMode = "sunday";
        state.slotIdx = 0;
      } else if (mins < toMin("09:00")) {
        state.liveMode = "before";
        state.slotIdx = 0;
      } else if (idx >= 0 && idx < 6) {
        state.liveMode = "active";
        state.slotIdx = idx;
      } else {
        // After 18:00 regular classes end
        state.liveMode = "after";
      }
      render();
    });

    function shiftToWeekday(targetJsDay) {
      const cur = parseYMD(state.ymd);
      const curDay = cur.getDay(); // 0 = Sun .. 6 = Sat
      const mondayOffset = curDay === 0 ? -6 : 1 - curDay;
      const target = new Date(cur.getFullYear(), cur.getMonth(), cur.getDate() + mondayOffset + (targetJsDay - 1));
      state.ymd = toYMD(target);
      dateInput.value = state.ymd;
      state.liveMode = null;
      render();
    }

    function renderDayStrip(dayName) {
      dayButtonsEl.replaceChildren();
      for (const d of SHORT_DAYS) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "seg-btn" + (dayName === d.full ? " active" : "");
        b.textContent = d.short;
        b.addEventListener("click", () => shiftToWeekday(d.jsDay));
        dayButtonsEl.appendChild(b);
      }
    }

    function visibleSlots() {
      return state.showEvening ? DATA.slots : DATA.slots.slice(0, 6);
    }

    function renderSlotStrip() {
      slotButtonsEl.replaceChildren();
      const slots = visibleSlots();
      const nowToday = state.ymd === toYMD(new Date());
      const liveIdx = nowToday ? currentCampusSlotIndex(new Date()) : -1;

      slots.forEach((st, idx) => {
        const btn = document.createElement("button");
        btn.type = "button";
        const isActive = state.view === "slot" && state.liveMode !== "after" && state.slotIdx === idx;
        btn.className = "slot-tab" + (isActive ? " active" : "") + (idx === liveIdx ? " is-current" : "");
        btn.textContent = `${st.start}–${st.end}`;
        btn.addEventListener("click", () => {
          state.view = "slot";
          state.slotIdx = idx;
          state.liveMode = null;
          render();
        });
        slotButtonsEl.appendChild(btn);
      });

      const moreBtn = document.createElement("button");
      moreBtn.type = "button";
      moreBtn.className = "slot-tab more-toggle";
      moreBtn.textContent = state.showEvening ? "Hide 18:00–21:00" : "+ 18:00–21:00";
      moreBtn.addEventListener("click", () => {
        state.showEvening = !state.showEvening;
        if (!state.showEvening && state.slotIdx >= 6) {
          state.slotIdx = 5;
        }
        render();
      });
      slotButtonsEl.appendChild(moreBtn);

      gridToggleBtn.classList.toggle("active", state.view === "grid");
      gridToggleBtn.textContent = state.view === "grid" ? "Viewing Full Day Grid" : "Full Day Grid";
      nowBtn.classList.toggle("active", state.liveMode !== null);
    }

    function syncFilterControls() {
      document.querySelectorAll("[data-filter]").forEach((group) => {
        const key = group.getAttribute("data-filter");
        group.querySelectorAll(".seg-btn").forEach((btn) => {
          btn.classList.toggle("active", btn.getAttribute("data-val") === state[key]);
        });
      });
      const hasCustom =
        state.block !== "ALL" ||
        state.floor !== "ALL" ||
        state.kind !== "ALL" ||
        state.status !== "ALL" ||
        state.query !== "";
      resetBtn.classList.toggle("visible", hasCustom);
    }

    function renderBanner(dayName, prettyDate) {
      bannerArea.replaceChildren();
      const now = new Date();
      const timeNow = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }).format(now);

      if (dayName === "Sunday") {
        const b = document.createElement("div");
        b.className = "banner warn";
        const msg = document.createElement("span");
        msg.textContent = `${prettyDate} is Sunday — no regular classes scheduled. All 38 rooms and labs are open.`;
        const acts = document.createElement("div");
        acts.className = "banner-actions";
        const monBtn = document.createElement("button");
        monBtn.type = "button";
        monBtn.className = "banner-btn";
        monBtn.textContent = "Check Monday 09:00 →";
        monBtn.addEventListener("click", () => {
          state.ymd = nextWeekdayYMD(parseYMD(state.ymd));
          dateInput.value = state.ymd;
          state.view = "slot";
          state.slotIdx = 0;
          state.liveMode = null;
          render();
        });
        acts.appendChild(monBtn);
        b.append(msg, acts);
        bannerArea.appendChild(b);
        return;
      }

      if (state.liveMode === "after") {
        const b = document.createElement("div");
        b.className = "banner live";
        const msg = document.createElement("span");
        msg.textContent = `Right now (${timeNow}) — scheduled classes ended at 18:00, so all C & S Block rooms are free.`;
        const acts = document.createElement("div");
        acts.className = "banner-actions";

        const tmrBtn = document.createElement("button");
        tmrBtn.type = "button";
        tmrBtn.className = "banner-btn";
        tmrBtn.textContent = "Check Next Morning (09:00) →";
        tmrBtn.addEventListener("click", () => {
          state.ymd = nextWeekdayYMD(now);
          dateInput.value = state.ymd;
          state.view = "slot";
          state.slotIdx = 0;
          state.liveMode = null;
          render();
        });

        const gridBtn = document.createElement("button");
        gridBtn.type = "button";
        gridBtn.className = "banner-btn";
        gridBtn.textContent = "See Today's Full Grid";
        gridBtn.addEventListener("click", () => {
          state.view = "grid";
          state.liveMode = null;
          render();
        });

        acts.append(tmrBtn, gridBtn);
        b.append(msg, acts);
        bannerArea.appendChild(b);
      } else if (state.liveMode === "before") {
        const b = document.createElement("div");
        b.className = "banner live";
        const msg = document.createElement("span");
        msg.textContent = `It's ${timeNow} — classes start at 09:00 (all rooms currently empty). Previewing 09:00–10:30 below.`;
        b.appendChild(msg);
        bannerArea.appendChild(b);
      } else if (state.liveMode === "active") {
        const st = DATA.slots[state.slotIdx];
        const minsLeft = Math.max(0, toMin(st.end) - (now.getHours() * 60 + now.getMinutes()));
        const b = document.createElement("div");
        b.className = "banner live";
        const msg = document.createElement("span");
        msg.textContent = `Live right now (${timeNow}) · ${st.start}–${st.end} slot in progress (${minsLeft} min remaining).`;
        b.appendChild(msg);
        bannerArea.appendChild(b);
      }
    }

    function baseFilteredRooms() {
      return DATA.rooms.filter((r) => {
        if (state.block !== "ALL" && r.block !== state.block) return false;
        if (state.floor !== "ALL" && r.floor !== state.floor) return false;
        if (state.kind !== "ALL" && r.kind !== state.kind) return false;
        return true;
      });
    }

    function groupRooms(rooms) {
      const map = new Map();
      for (const r of rooms) {
        const key = `${r.block}-${r.floor}`;
        if (!map.has(key)) {
          map.set(key, {
            block: r.block,
            floorLabel: r.floorLabel,
            rooms: []
          });
        }
        map.get(key).rooms.push(r);
      }
      return Array.from(map.values());
    }

    function render() {
      const dayName = getDayName(state.ymd);
      const prettyDate = formatPrettyDate(state.ymd);

      renderDayStrip(dayName);
      renderSlotStrip();
      syncFilterControls();
      renderBanner(dayName, prettyDate);

      if (state.view === "slot") {
        renderSlotView(dayName, prettyDate);
      } else {
        renderGridView(dayName, prettyDate);
      }
    }

    function renderSlotView(dayName, prettyDate) {
      summaryArea.replaceChildren();
      resultsArea.replaceChildren();

      const isAfterHours = state.liveMode === "after";
      const slot = DATA.slots[state.slotIdx];
      const q = state.query.toLowerCase();
      const candidateRooms = baseFilteredRooms();

      let totalFree = 0;
      let totalReserved = 0;
      let totalBusy = 0;
      const cards = [];

      for (const room of candidateRooms) {
        const sessions = (dayName === "Sunday" || isAfterHours)
          ? []
          : sessionsForRoomSlot(room.code, dayName, slot.start, slot.end);
        const reservation = isAfterHours
          ? null
          : reservationForRoomSlot(room.code, state.ymd, slot.start, slot.end);

        if (q) {
          const roomHit = roomMatchesText(room, q);
          const sessionHit = sessions.some((s) => sessionMatchesText(s, q));
          const resHit = reservationMatchesText(reservation, q);
          if (!roomHit && !sessionHit && !resHit) continue;
        }

        let cardState = "free";
        if (sessions.length > 0) {
          cardState = "busy";
          totalBusy++;
        } else if (reservation) {
          cardState = "reserved";
          totalReserved++;
        } else {
          totalFree++;
        }

        if (state.status === "FREE" && cardState !== "free") continue;
        if (state.status === "RESERVED" && cardState !== "reserved") continue;
        if (state.status === "BUSY" && cardState !== "busy") continue;

        cards.push({ room, sessions, reservation, cardState });
      }

      // Summary Bar + Stacked 3-Color Meter (Green / Orange / Red)
      const totalMatched = totalFree + totalReserved + totalBusy;
      const pctFree = totalMatched > 0 ? Math.round((totalFree / totalMatched) * 100) : 0;
      const pctRes = totalMatched > 0 ? Math.round((totalReserved / totalMatched) * 100) : 0;
      const pctBusy = totalMatched > 0 ? Math.max(0, 100 - pctFree - pctRes) : 0;

      const sumCard = document.createElement("div");
      sumCard.className = "summary-card";
      const sumTop = document.createElement("div");
      sumTop.className = "summary-top";

      const heading = document.createElement("div");
      heading.className = "summary-heading";
      heading.textContent = isAfterHours
        ? `${prettyDate} · After 18:00 (Right Now)`
        : `${prettyDate} · ${slot.start} – ${slot.end}`;

      const sub = document.createElement("span");
      sub.className = "summary-sub";
      sub.textContent = totalMatched > 0 ? `(${pctFree}% free)` : "";
      heading.appendChild(sub);

      const counts = document.createElement("div");
      counts.className = "counts";
      const freePill = document.createElement("span");
      freePill.className = "count-pill free";
      freePill.textContent = `${totalFree} Free`;
      counts.appendChild(freePill);
      if (totalReserved > 0 || state.status === "RESERVED") {
        const resPill = document.createElement("span");
        resPill.className = "count-pill res";
        resPill.textContent = `${totalReserved} Reserved`;
        counts.appendChild(resPill);
      }
      const busyPill = document.createElement("span");
      busyPill.className = "count-pill busy";
      busyPill.textContent = `${totalBusy} In Use`;
      counts.appendChild(busyPill);

      sumTop.append(heading, counts);
      const track = document.createElement("div");
      track.className = "meter-track";
      const fillFree = document.createElement("div");
      fillFree.className = "meter-fill free";
      const fillRes = document.createElement("div");
      fillRes.className = "meter-fill res";
      const fillBusy = document.createElement("div");
      fillBusy.className = "meter-fill busy";
      track.append(fillFree, fillRes, fillBusy);
      sumCard.append(sumTop, track);
      summaryArea.appendChild(sumCard);

      requestAnimationFrame(() => {
        fillFree.style.width = `${totalFree > 0 ? pctFree : 0}%`;
        fillRes.style.width = `${totalReserved > 0 ? pctRes : 0}%`;
        fillBusy.style.width = `${totalBusy > 0 ? pctBusy : 0}%`;
      });

      if (cards.length === 0) {
        renderSmartEmptyState(dayName, candidateRooms, q, isAfterHours);
        return;
      }

      const groups = groupRooms(cards.map((c) => c.room));
      const cardMap = new Map(cards.map((c) => [c.room.code, c]));
      let cardIndex = 0;

      for (const g of groups) {
        const sec = document.createElement("section");
        sec.className = "floor-group";

        const hdr = document.createElement("div");
        hdr.className = "floor-header";
        const h3 = document.createElement("h3");
        h3.className = "floor-title";
        const bTag = document.createElement("span");
        bTag.className = "block-tag";
        bTag.textContent = `${g.block} Block`;
        const fText = document.createElement("span");
        fText.textContent = g.floorLabel;
        h3.append(bTag, fText);

        const gFree = g.rooms.filter((r) => cardMap.get(r.code).cardState === "free").length;
        const gRes = g.rooms.filter((r) => cardMap.get(r.code).cardState === "reserved").length;
        const stat = document.createElement("span");
        stat.className = "floor-stat";
        if (state.status === "BUSY") {
          stat.textContent = `${g.rooms.length} in use`;
        } else if (state.status === "RESERVED") {
          stat.textContent = `${gRes} reserved`;
        } else {
          stat.textContent = gRes > 0
            ? `${gFree} free · ${gRes} reserved`
            : `${gFree} of ${g.rooms.length} free`;
        }

        hdr.append(h3, stat);
        sec.appendChild(hdr);

        const grid = document.createElement("div");
        grid.className = "room-grid";

        for (const r of g.rooms) {
          const item = cardMap.get(r.code);
          const card = document.createElement("div");
          card.className = "room-card " + (
            item.cardState === "free" ? "is-free" :
            item.cardState === "reserved" ? "is-reserved" : "is-busy"
          );
          card.setAttribute("role", "button");
          card.setAttribute("tabindex", "0");
          card.style.setProperty("--i", String(Math.min(cardIndex++, 20)));
          card.addEventListener("click", () => openRoomModal(r.code, dayName));
          card.addEventListener("keydown", (e) => {
            if (e.key === "Enter" || e.key === " ") {
              e.preventDefault();
              openRoomModal(r.code, dayName);
            }
          });

          const head = document.createElement("div");
          head.className = "card-head";
          const titleWrap = document.createElement("div");
          const codeEl = document.createElement("div");
          codeEl.className = "room-code";
          codeEl.textContent = r.code;
          const metaEl = document.createElement("div");
          metaEl.className = "room-sub";
          const cap = r.capacity ? ` · ${r.capacity} seats` : "";
          metaEl.textContent = `${r.label}${cap}`;
          titleWrap.append(codeEl, metaEl);

          const badge = document.createElement("span");
          badge.className = "badge " + (
            item.cardState === "free" ? "free" :
            item.cardState === "reserved" ? "res" : "busy"
          );
          const dot = document.createElement("span");
          dot.className = "badge-dot";
          const bTxt = document.createElement("span");
          bTxt.textContent = item.cardState === "free" ? "Free" :
            item.cardState === "reserved" ? "Reserved" : "In Use";
          badge.append(dot, bTxt);
          head.append(titleWrap, badge);
          card.appendChild(head);

          if (item.cardState === "free") {
            const info = document.createElement("div");
            info.className = "free-info";
            const until = document.createElement("span");
            until.textContent = isAfterHours
              ? "Open all evening"
              : freeUntilText(r.code, dayName, state.ymd, state.slotIdx);
            const bookBtn = document.createElement("button");
            bookBtn.type = "button";
            bookBtn.className = "card-book-btn";
            bookBtn.textContent = "Book →";
            bookBtn.addEventListener("click", (e) => {
              e.stopPropagation();
              openRoomModal(r.code, dayName, slot.start + "-" + slot.end);
            });
            info.append(until, bookBtn);
            card.appendChild(info);
          } else if (item.cardState === "reserved") {
            const res = item.reservation;
            const box = document.createElement("div");
            box.className = "res-info";
            const top = document.createElement("div");
            top.className = "res-top";
            const slotLbl = document.createElement("span");
            slotLbl.textContent = `${res.start}–${res.end}` + (res.section ? ` · ${res.section}` : "");
            const cancelBtn = document.createElement("button");
            cancelBtn.type = "button";
            cancelBtn.className = "card-cancel-btn";
            cancelBtn.textContent = "Cancel";
            cancelBtn.addEventListener("click", async (e) => {
              e.stopPropagation();
              try {
                await apiCancelReservation(res.id);
                showToast(`Canceled booking for ${r.code} (${res.start}–${res.end}).`, "free");
                render();
              } catch (err) {
                showToast(err.message, "busy");
              }
            });
            top.append(slotLbl, cancelBtn);
            const tEl = document.createElement("div");
            tEl.className = "res-teacher";
            tEl.textContent = res.teacher;
            box.append(top, tEl);
            if (res.purpose) {
              const pEl = document.createElement("div");
              pEl.className = "res-note";
              pEl.textContent = res.purpose;
              box.appendChild(pEl);
            }
            card.appendChild(box);
          } else {
            const wrap = document.createElement("div");
            for (const s of item.sessions) {
              const box = document.createElement("div");
              box.className = "busy-info";
              const top = document.createElement("div");
              top.className = "busy-top";
              const secLabel = document.createElement("span");
              secLabel.textContent = `${s.sections.join(", ")} · ${s.start}–${s.end}`;
              top.appendChild(secLabel);
              if (s.note) {
                const tag = document.createElement("span");
                tag.className = "tag-1h";
                tag.textContent = "1h class";
                tag.title = "1-hour lecture inside this 1.5-hr slot";
                top.appendChild(tag);
              }
              const courseEl = document.createElement("div");
              courseEl.className = "busy-course";
              courseEl.textContent = s.course;
              const teacherEl = document.createElement("div");
              teacherEl.className = "busy-teacher";
              teacherEl.textContent = s.teacher;
              box.append(top, courseEl, teacherEl);
              wrap.appendChild(box);
            }
            card.appendChild(wrap);
          }

          grid.appendChild(card);
        }

        sec.appendChild(grid);
        resultsArea.appendChild(sec);
      }
    }

    function renderSmartEmptyState(dayName, candidateRooms, q, isAfterHours) {
      const box = document.createElement("div");
      box.className = "empty-state";
      const h3 = document.createElement("h3");
      const p = document.createElement("p");
      const chips = document.createElement("div");
      chips.className = "helper-chips";

      const roomCodes = new Set(candidateRooms.map((r) => r.code));

      // Case 1: Status = RESERVED when 0 rooms are reserved
      if (!q && state.status === "RESERVED") {
        h3.textContent = "No rooms are reserved yet";
        p.textContent = "Switch to Free rooms and click 'Book →' on any open slot to reserve it for a teacher.";
        const showFreeBtn = document.createElement("button");
        showFreeBtn.type = "button";
        showFreeBtn.className = "helper-chip";
        showFreeBtn.textContent = "Browse Free Rooms →";
        showFreeBtn.addEventListener("click", () => {
          state.status = "FREE";
          render();
        });
        chips.appendChild(showFreeBtn);
        box.append(h3, p, chips);
        resultsArea.appendChild(box);
        return;
      }

      // Case 2: Status = BUSY when 0 rooms are busy (e.g., Sunday, Saturday, After Hours, or Evening slot)
      if (!q && state.status === "BUSY") {
        h3.textContent = "No rooms are in use during this time";
        p.textContent = isAfterHours
          ? "Regular classes ended at 18:00 — every matching room is free right now."
          : "Every matching room is free in this slot.";
        const showFreeBtn = document.createElement("button");
        showFreeBtn.type = "button";
        showFreeBtn.className = "helper-chip";
        showFreeBtn.textContent = "Show Free Rooms →";
        showFreeBtn.addEventListener("click", () => {
          state.status = "FREE";
          render();
        });
        chips.appendChild(showFreeBtn);
        box.append(h3, p, chips);
        resultsArea.appendChild(box);
        return;
      }

      // Case 2: Searching for a section/course/teacher while Status = FREE
      if (q && state.status === "FREE") {
        const slot = DATA.slots[state.slotIdx];
        const busyHits = candidateRooms.filter((r) =>
          sessionsForRoomSlot(r.code, dayName, slot.start, slot.end).some((s) => sessionMatchesText(s, q))
        );
        if (busyHits.length > 0) {
          h3.textContent = `"${state.query}" is currently in class`;
          p.textContent = `You have the "Free" filter selected, hiding ${busyHits.length} in-use room(s) matching "${state.query}".`;
          const btn = document.createElement("button");
          btn.type = "button";
          btn.className = "helper-chip";
          btn.textContent = `Show "${state.query}" (${busyHits.map((r) => r.code).join(", ")}) →`;
          btn.addEventListener("click", () => {
            state.status = "ALL";
            render();
          });
          chips.appendChild(btn);
          box.append(h3, p, chips);
          resultsArea.appendChild(box);
          return;
        }
      }

      // Case 3: Search query has classes in OTHER slots today!
      if (q) {
        const otherSlotsToday = [];
        DATA.slots.forEach((st, idx) => {
          const hits = [];
          for (const code of roomCodes) {
            const sess = sessionsForRoomSlot(code, dayName, st.start, st.end);
            if (sess.some((s) => sessionMatchesText(s, q))) {
              hits.push(code);
            }
          }
          if (hits.length > 0) {
            otherSlotsToday.push({ idx, st, hits });
          }
        });

        if (otherSlotsToday.length > 0) {
          h3.textContent = `No match in this slot for "${state.query}"`;
          p.textContent = `Found "${state.query}" in ${otherSlotsToday.length} other time slot(s) on ${dayName}:`;
          for (const item of otherSlotsToday) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "helper-chip";
            btn.textContent = `${item.st.start}–${item.st.end} (${item.hits.join(", ")})`;
            btn.addEventListener("click", () => {
              if (item.idx >= 6) state.showEvening = true;
              state.view = "slot";
              state.slotIdx = item.idx;
              state.liveMode = null;
              if (state.status === "FREE") state.status = "ALL";
              render();
            });
            chips.appendChild(btn);
          }
          const gridBtn = document.createElement("button");
          gridBtn.type = "button";
          gridBtn.className = "helper-chip";
          gridBtn.textContent = "See all in Full Day Grid →";
          gridBtn.addEventListener("click", () => {
            state.view = "grid";
            state.liveMode = null;
            if (state.status === "FREE") state.status = "ALL";
            render();
          });
          chips.appendChild(gridBtn);
          box.append(h3, p, chips);
          resultsArea.appendChild(box);
          return;
        }

        // Case 4: Check other days of the week for that query
        const otherDays = SHORT_DAYS.filter((d) =>
          DATA.entries.some((e) => e.day === d.full && roomCodes.has(e.room) && sessionMatchesText(e, q))
        );
        if (otherDays.length > 0) {
          h3.textContent = `No classes for "${state.query}" on ${dayName}`;
          p.textContent = `"${state.query}" is scheduled on:`;
          for (const d of otherDays) {
            const btn = document.createElement("button");
            btn.type = "button";
            btn.className = "helper-chip";
            btn.textContent = `${d.full} →`;
            btn.addEventListener("click", () => {
              state.view = "grid";
              if (state.status === "FREE") state.status = "ALL";
              shiftToWeekday(d.jsDay);
            });
            chips.appendChild(btn);
          }
          box.append(h3, p, chips);
          resultsArea.appendChild(box);
          return;
        }
      }

      h3.textContent = "No rooms match your current filters";
      p.textContent = "Try clearing the search box or resetting the block/floor filters.";
      const resetChip = document.createElement("button");
      resetChip.type = "button";
      resetChip.className = "helper-chip";
      resetChip.textContent = "Reset all filters";
      resetChip.addEventListener("click", () => resetBtn.click());
      chips.appendChild(resetChip);
      box.append(h3, p, chips);
      resultsArea.appendChild(box);
    }

    function renderGridView(dayName, prettyDate) {
      summaryArea.replaceChildren();
      resultsArea.replaceChildren();

      const slots = visibleSlots();
      const q = state.query.toLowerCase();
      const candidateRooms = baseFilteredRooms();
      const nowToday = state.ymd === toYMD(new Date());
      const liveIdx = nowToday ? currentCampusSlotIndex(new Date()) : -1;

      const rows = [];
      let totalFreeCells = 0;
      let totalResCells = 0;
      let totalBusyCells = 0;

      for (const room of candidateRooms) {
        const roomHit = q ? roomMatchesText(room, q) : true;
        const slotCells = slots.map((st) => {
          const sessions = sessionsForRoomSlot(room.code, dayName, st.start, st.end);
          const reservation = sessions.length === 0
            ? reservationForRoomSlot(room.code, state.ymd, st.start, st.end)
            : null;
          const cellState = sessions.length > 0 ? "busy" : (reservation ? "reserved" : "free");
          const hasQueryMatch = q
            ? (sessions.some((s) => sessionMatchesText(s, q)) || reservationMatchesText(reservation, q))
            : false;
          return { st, sessions, reservation, cellState, hasQueryMatch };
        });

        if (q && !roomHit && !slotCells.some((c) => c.hasQueryMatch)) {
          continue;
        }

        const freeSlotsCount = slotCells.filter((c) => c.cellState === "free").length;
        const resSlotsCount = slotCells.filter((c) => c.cellState === "reserved").length;
        const busySlotsCount = slotCells.filter((c) => c.cellState === "busy").length;

        if (state.status === "FREE" && freeSlotsCount === 0) continue;
        if (state.status === "RESERVED" && resSlotsCount === 0) continue;
        if (state.status === "BUSY" && busySlotsCount === 0) continue;

        totalFreeCells += freeSlotsCount;
        totalResCells += resSlotsCount;
        totalBusyCells += busySlotsCount;
        rows.push({ room, slotCells, freeSlotsCount, resSlotsCount, busySlotsCount, roomHit });
      }

      const totalCells = totalFreeCells + totalResCells + totalBusyCells;
      const pctFree = totalCells > 0 ? Math.round((totalFreeCells / totalCells) * 100) : 0;
      const pctRes = totalCells > 0 ? Math.round((totalResCells / totalCells) * 100) : 0;
      const pctBusy = totalCells > 0 ? Math.max(0, 100 - pctFree - pctRes) : 0;

      const sumCard = document.createElement("div");
      sumCard.className = "summary-card";
      const sumTop = document.createElement("div");
      sumTop.className = "summary-top";

      const heading = document.createElement("div");
      heading.className = "summary-heading";
      heading.textContent = `${prettyDate} · Full Day Schedule`;
      const sub = document.createElement("span");
      sub.className = "summary-sub";
      sub.textContent = rows.length > 0 ? `(${rows.length} rooms · ${pctFree}% open slots)` : "";
      heading.appendChild(sub);

      const counts = document.createElement("div");
      counts.className = "counts";
      const freePill = document.createElement("span");
      freePill.className = "count-pill free";
      freePill.textContent = `${totalFreeCells} Free Slots`;
      counts.appendChild(freePill);
      if (totalResCells > 0 || state.status === "RESERVED") {
        const resPill = document.createElement("span");
        resPill.className = "count-pill res";
        resPill.textContent = `${totalResCells} Reserved`;
        counts.appendChild(resPill);
      }
      const busyPill = document.createElement("span");
      busyPill.className = "count-pill busy";
      busyPill.textContent = `${totalBusyCells} In Use Slots`;
      counts.appendChild(busyPill);

      sumTop.append(heading, counts);
      const track = document.createElement("div");
      track.className = "meter-track";
      const fillFree = document.createElement("div");
      fillFree.className = "meter-fill free";
      const fillRes = document.createElement("div");
      fillRes.className = "meter-fill res";
      const fillBusy = document.createElement("div");
      fillBusy.className = "meter-fill busy";
      track.append(fillFree, fillRes, fillBusy);
      sumCard.append(sumTop, track);
      summaryArea.appendChild(sumCard);

      requestAnimationFrame(() => {
        fillFree.style.width = `${totalFreeCells > 0 ? pctFree : 0}%`;
        fillRes.style.width = `${totalResCells > 0 ? pctRes : 0}%`;
        fillBusy.style.width = `${totalBusyCells > 0 ? pctBusy : 0}%`;
      });

      if (rows.length === 0) {
        renderSmartEmptyState(dayName, candidateRooms, q, false);
        return;
      }

      const groups = groupRooms(rows.map((r) => r.room));
      const rowMap = new Map(rows.map((r) => [r.room.code, r]));

      for (const g of groups) {
        const sec = document.createElement("section");
        sec.className = "floor-group";

        const hdr = document.createElement("div");
        hdr.className = "floor-header";
        const h3 = document.createElement("h3");
        h3.className = "floor-title";
        const bTag = document.createElement("span");
        bTag.className = "block-tag";
        bTag.textContent = `${g.block} Block`;
        const fText = document.createElement("span");
        fText.textContent = g.floorLabel;
        h3.append(bTag, fText);

        const stat = document.createElement("span");
        stat.className = "floor-stat";
        stat.textContent = `${g.rooms.length} room${g.rooms.length === 1 ? "" : "s"}`;
        hdr.append(h3, stat);
        sec.appendChild(hdr);

        const wrap = document.createElement("div");
        wrap.className = "grid-wrap";
        const table = document.createElement("table");
        table.className = "day-grid";

        const thead = document.createElement("thead");
        const htr = document.createElement("tr");
        const roomTh = document.createElement("th");
        roomTh.textContent = "Room";
        htr.appendChild(roomTh);
        slots.forEach((st, idx) => {
          const th = document.createElement("th");
          if (idx === liveIdx) th.className = "current-col";
          th.textContent = `${st.start}–${st.end}`;
          htr.appendChild(th);
        });
        thead.appendChild(htr);
        table.appendChild(thead);

        const tbody = document.createElement("tbody");
        for (const r of g.rooms) {
          const rowData = rowMap.get(r.code);
          const tr = document.createElement("tr");
          tr.addEventListener("click", () => openRoomModal(r.code, dayName));

          const rTd = document.createElement("td");
          rTd.className = "room-cell";
          const codeEl = document.createElement("div");
          codeEl.className = "room-cell-code";
          codeEl.textContent = r.code;
          const metaEl = document.createElement("div");
          metaEl.className = "room-cell-meta";
          const cap = r.capacity ? ` · ${r.capacity}` : "";
          metaEl.textContent = `${r.label}${cap} · ${rowData.freeSlotsCount}/${slots.length} free`;
          rTd.append(codeEl, metaEl);
          tr.appendChild(rTd);

          for (const cell of rowData.slotCells) {
            const td = document.createElement("td");
            if (cell.cellState === "free") {
              const span = document.createElement("span");
              span.className = "grid-free";
              if (state.status === "BUSY" || state.status === "RESERVED" || (q && !rowData.roomHit)) {
                span.classList.add("dimmed");
              }
              span.textContent = "Free";
              td.appendChild(span);
            } else if (cell.cellState === "reserved") {
              const res = cell.reservation;
              const isMatch = q && reservationMatchesText(res, q);
              const box = document.createElement("div");
              box.className = "grid-reserved";
              if (state.status === "FREE" || state.status === "BUSY" || (q && !rowData.roomHit && !isMatch)) {
                box.classList.add("dimmed");
              }
              if (isMatch) {
                box.classList.add("matched-ring");
              }
              const tagLine = document.createElement("div");
              tagLine.className = "grid-res-tag";
              tagLine.textContent = res.section ? `Reserved · ${res.section}` : "Reserved";
              const tLine = document.createElement("div");
              tLine.className = "grid-course";
              tLine.textContent = res.teacher;
              box.append(tagLine, tLine);
              if (res.purpose) {
                const pLine = document.createElement("div");
                pLine.className = "grid-teacher";
                pLine.textContent = res.purpose;
                box.appendChild(pLine);
              }
              td.appendChild(box);
            } else {
              for (const s of cell.sessions) {
                const isMatch = q && sessionMatchesText(s, q);
                const box = document.createElement("div");
                box.className = "grid-busy";
                if (state.status === "FREE" || state.status === "RESERVED" || (q && !rowData.roomHit && !isMatch)) {
                  box.classList.add("dimmed");
                }
                if (isMatch) {
                  box.classList.add("matched-ring");
                }

                const secLine = document.createElement("div");
                secLine.className = "grid-sec";
                const secTxt = document.createElement("span");
                secTxt.textContent = s.sections.join(", ");
                secLine.appendChild(secTxt);
                if (s.note) {
                  const tag = document.createElement("span");
                  tag.className = "tag-1h";
                  tag.textContent = "1h";
                  secLine.appendChild(tag);
                }

                const cLine = document.createElement("div");
                cLine.className = "grid-course";
                cLine.textContent = s.course;
                const tLine = document.createElement("div");
                tLine.className = "grid-teacher";
                tLine.textContent = s.teacher;

                box.append(secLine, cLine, tLine);
                td.appendChild(box);
              }
            }
            tr.appendChild(td);
          }

          tbody.appendChild(tr);
        }

        table.appendChild(tbody);
        wrap.appendChild(table);
        sec.appendChild(wrap);
        resultsArea.appendChild(sec);
      }
    }

    // Room Schedule & Booking Modal
    const modalBackdrop = document.getElementById("modal-backdrop");
    const modalCodeEl = document.getElementById("modal-room-code");
    const modalMetaEl = document.getElementById("modal-room-meta");
    const modalDaysEl = document.getElementById("modal-days");
    const modalDateNoteEl = document.getElementById("modal-date-note");
    const modalTimelineEl = document.getElementById("modal-timeline");
    const modalCloseBtn = document.getElementById("modal-close");

    function openRoomModal(roomCode, dayName, autoBookSlotKey = null) {
      state.modalRoom = DATA.rooms.find((r) => r.code === roomCode);
      if (!state.modalRoom) return;
      if (dayName === "Sunday") {
        state.modalDay = "Monday";
        state.modalYmd = nextWeekdayYMD(parseYMD(state.ymd));
      } else {
        state.modalDay = dayName;
        state.modalYmd = state.ymd;
      }
      state.bookingSlotKey = autoBookSlotKey;
      modalBackdrop.classList.add("open");
      renderModalContent();
      if (autoBookSlotKey) {
        requestAnimationFrame(() => {
          const inp = modalTimelineEl.querySelector(".book-input");
          if (inp) {
            inp.scrollIntoView({ behavior: "smooth", block: "center" });
            inp.focus();
          }
        });
      }
    }

    function closeRoomModal() {
      modalBackdrop.classList.remove("open");
      state.modalRoom = null;
      state.bookingSlotKey = null;
    }

    modalCloseBtn.addEventListener("click", closeRoomModal);
    modalBackdrop.addEventListener("click", (e) => {
      if (e.target === modalBackdrop) closeRoomModal();
    });
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && modalBackdrop.classList.contains("open")) {
        closeRoomModal();
      }
    });

    function renderModalContent() {
      const r = state.modalRoom;
      if (!r) return;
      modalCodeEl.textContent = r.code;
      const cap = r.capacity ? ` · ${r.capacity} seats` : "";
      modalMetaEl.textContent = `${r.block} Block · ${r.floorLabel} · ${r.label}${cap}`;

      modalDaysEl.replaceChildren();
      for (const d of SHORT_DAYS) {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "seg-btn" + (state.modalDay === d.full ? " active" : "");
        b.textContent = d.short;
        b.addEventListener("click", () => {
          state.modalDay = d.full;
          state.modalYmd = dateForWeekday(state.modalYmd, d.jsDay);
          state.bookingSlotKey = null;
          renderModalContent();
        });
        modalDaysEl.appendChild(b);
      }

      modalDateNoteEl.replaceChildren();
      const dateSpan = document.createElement("span");
      dateSpan.textContent = `Bookings apply to ${formatPrettyDate(state.modalYmd)}`;
      const storageSpan = document.createElement("span");
      storageSpan.textContent = state.reservationsPersistent
        ? "Saved on server"
        : "Saved in this browser";
      modalDateNoteEl.append(dateSpan, storageSpan);

      modalTimelineEl.replaceChildren();
      const slots = visibleSlots();
      const highlightCurrentSlot =
        state.view === "slot" &&
        state.liveMode !== "after" &&
        state.ymd === state.modalYmd;

      slots.forEach((st, idx) => {
        const slotKey = `${st.start}-${st.end}`;
        const sessions = sessionsForRoomSlot(r.code, state.modalDay, st.start, st.end);
        const res = sessions.length === 0
          ? reservationForRoomSlot(r.code, state.modalYmd, st.start, st.end)
          : null;

        const row = document.createElement("div");
        row.className = "tl-row"
          + (highlightCurrentSlot && idx === state.slotIdx ? " selected-slot" : "")
          + (res ? " is-reserved" : "");

        const timeEl = document.createElement("div");
        timeEl.className = "tl-time";
        timeEl.textContent = `${st.start} – ${st.end}`;

        const bodyEl = document.createElement("div");

        if (sessions.length === 0 && !res) {
          const freeBar = document.createElement("div");
          freeBar.className = "tl-free";
          const lbl = document.createElement("span");
          lbl.textContent = "Free";
          const bookBtn = document.createElement("button");
          bookBtn.type = "button";
          bookBtn.className = "card-book-btn";
          bookBtn.textContent = state.bookingSlotKey === slotKey ? "Booking..." : "Book for teacher";
          bookBtn.addEventListener("click", () => {
            state.bookingSlotKey = state.bookingSlotKey === slotKey ? null : slotKey;
            renderModalContent();
            if (state.bookingSlotKey === slotKey) {
              requestAnimationFrame(() => {
                const inp = modalTimelineEl.querySelector(".book-input");
                if (inp) inp.focus();
              });
            }
          });
          freeBar.append(lbl, bookBtn);
          bodyEl.appendChild(freeBar);

          if (state.bookingSlotKey === slotKey) {
            const form = document.createElement("form");
            form.className = "book-form";

            const teacherInp = document.createElement("input");
            teacherInp.type = "text";
            teacherInp.className = "book-input";
            teacherInp.placeholder = "Teacher name (required)";
            teacherInp.setAttribute("list", "teacher-options");
            teacherInp.required = true;

            const gridRow = document.createElement("div");
            gridRow.className = "book-form-grid";
            const secInp = document.createElement("input");
            secInp.type = "text";
            secInp.className = "book-input";
            secInp.placeholder = "Section (optional, e.g. BCS 5A)";
            const purpInp = document.createElement("input");
            purpInp.type = "text";
            purpInp.className = "book-input";
            purpInp.placeholder = "Purpose (e.g. Makeup class)";
            gridRow.append(secInp, purpInp);

            const errEl = document.createElement("div");
            errEl.className = "book-error";

            const actions = document.createElement("div");
            actions.className = "book-form-actions";
            const submitBtn = document.createElement("button");
            submitBtn.type = "submit";
            submitBtn.className = "btn-book-confirm";
            submitBtn.textContent = "Confirm Reservation";
            const cancelFormBtn = document.createElement("button");
            cancelFormBtn.type = "button";
            cancelFormBtn.className = "btn-book-cancel";
            cancelFormBtn.textContent = "Cancel";
            cancelFormBtn.addEventListener("click", () => {
              state.bookingSlotKey = null;
              renderModalContent();
            });
            actions.append(submitBtn, cancelFormBtn);

            form.addEventListener("submit", async (e) => {
              e.preventDefault();
              errEl.textContent = "";
              submitBtn.disabled = true;
              try {
                const created = await apiCreateReservation({
                  date: state.modalYmd,
                  room: r.code,
                  start: st.start,
                  end: st.end,
                  teacher: teacherInp.value.trim(),
                  section: secInp.value.trim(),
                  purpose: purpInp.value.trim()
                });
                state.bookingSlotKey = null;
                showToast(`Reserved ${r.code} (${st.start}–${st.end}) for ${created.teacher}.`, "res");
                render();
                renderModalContent();
              } catch (err) {
                errEl.textContent = err.message;
                submitBtn.disabled = false;
              }
            });

            form.append(teacherInp, gridRow, errEl, actions);
            bodyEl.appendChild(form);
          }
        } else if (res) {
          bodyEl.className = "tl-res-box";
          const head = document.createElement("div");
          head.className = "tl-res-head";
          const badge = document.createElement("span");
          badge.className = "res-badge-inline";
          badge.textContent = res.section ? `Reserved · ${res.section}` : "Reserved";
          const cancelBtn = document.createElement("button");
          cancelBtn.type = "button";
          cancelBtn.className = "card-cancel-btn";
          cancelBtn.textContent = "Cancel Booking";
          cancelBtn.addEventListener("click", async () => {
            try {
              await apiCancelReservation(res.id);
              showToast(`Canceled booking for ${r.code} (${st.start}–${st.end}).`, "free");
              render();
              renderModalContent();
            } catch (err) {
              showToast(err.message, "busy");
            }
          });
          head.append(badge, cancelBtn);
          const tEl = document.createElement("div");
          tEl.className = "res-teacher";
          tEl.textContent = res.teacher;
          bodyEl.append(head, tEl);
          if (res.purpose) {
            const pEl = document.createElement("div");
            pEl.className = "res-note";
            pEl.textContent = res.purpose;
            bodyEl.appendChild(pEl);
          }
        } else {
          bodyEl.className = "tl-busy";
          for (const s of sessions) {
            const item = document.createElement("div");
            const secRow = document.createElement("div");
            secRow.className = "tl-sec-row";

            for (const secName of s.sections) {
              const chip = document.createElement("button");
              chip.type = "button";
              chip.className = "sec-jump";
              chip.title = `View all ${secName} classes on ${state.modalDay}`;
              chip.textContent = secName;
              chip.addEventListener("click", () => {
                const targetDay = SHORT_DAYS.find((d) => d.full === state.modalDay);
                closeRoomModal();
                state.query = secName;
                searchInput.value = secName;
                clearSearchBtn.classList.add("visible");
                state.block = "ALL";
                state.floor = "ALL";
                state.kind = "ALL";
                state.status = "ALL";
                state.view = "grid";
                if (targetDay) shiftToWeekday(targetDay.jsDay);
                else render();
              });
              secRow.appendChild(chip);
            }

            if (s.note) {
              const tag = document.createElement("span");
              tag.className = "tag-1h";
              tag.textContent = "1h class";
              secRow.appendChild(tag);
            }

            const cEl = document.createElement("div");
            cEl.className = "busy-course";
            cEl.textContent = s.course;
            const tEl = document.createElement("div");
            tEl.className = "busy-teacher";
            tEl.textContent = s.teacher;

            item.append(secRow, cEl, tEl);
            bodyEl.appendChild(item);
          }
        }

        row.append(timeEl, bodyEl);
        modalTimelineEl.appendChild(row);
      });
    }

    render();
  </script>
</body>
</html>
"""


def render_page() -> bytes:
    payload_json = json.dumps(build_payload(), ensure_ascii=False).replace("</", "<\\/")
    return PAGE_TEMPLATE.replace("__PAYLOAD_JSON__", payload_json).encode("utf-8")


class PortalHandler(BaseHTTPRequestHandler):
    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict[str, object]) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self._send_bytes(status, body, "application/json; charset=utf-8")

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path in ("/", "/index.html"):
            self._send_bytes(200, render_page(), "text/html; charset=utf-8")
        elif parsed.path == "/api/timetable":
            self._send_json(200, build_payload())
        elif parsed.path == "/api/reservations":
            items, persistent = load_reservations()
            self._send_json(200, {"reservations": items, "persistent": persistent})
        elif parsed.path in ("/logo.png", "/favicon.ico") and LOGO_PATH.is_file():
            self._send_bytes(200, LOGO_PATH.read_bytes(), "image/png")
        else:
            self.send_error(404, "Page not found")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path != "/api/reservations":
            self._send_json(404, {"error": "Endpoint not found."})
            return

        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = 0
        if length <= 0 or length > 16384:
            self._send_json(400, {"error": "Invalid request body size."})
            return

        try:
            raw = self.rfile.read(length).decode("utf-8")
            data = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json(400, {"error": "Request body must be valid JSON."})
            return

        if not isinstance(data, dict):
            self._send_json(400, {"error": "JSON payload must be an object."})
            return

        status, response = create_reservation(data)
        self._send_json(status, response)

    def do_DELETE(self) -> None:
        parsed = urlparse(self.path)
        prefix = "/api/reservations/"
        if not parsed.path.startswith(prefix):
            self._send_json(404, {"error": "Endpoint not found."})
            return

        res_id = unquote(parsed.path[len(prefix):]).strip()
        if not res_id:
            self._send_json(400, {"error": "Missing reservation ID."})
            return

        status, response = delete_reservation(res_id)
        self._send_json(status, response)

    def log_message(self, format: str, *args: object) -> None:
        print(f"{datetime.now().isoformat(timespec='seconds')} - {format % args}")


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), PortalHandler)
    print(f"University Room Availability is running at http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping the portal.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
