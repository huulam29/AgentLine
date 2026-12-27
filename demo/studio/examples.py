"""What the demo studio's runs are about: inputs a real person could have, and the stand-in AI's
answer for each step (`fake_ai.py` finds it by the `key`, words from the input).

Every everyday template has its own example here too, so "Try it with an example" gives a
result that fits the text on screen.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Example:
    pipeline: str
    key: str  # words of the input that no other example of this pipeline has
    payload: dict[str, Any] | None  # None: the template's own example
    answers: dict[str, Any] = field(default_factory=dict)  # words of the prompt -> the answer
    seed: bool = True  # False: not run by itself at the start (e.g. it opens a real web page)


_NOTES = "You turn rough meeting notes"
_REPLY = "You draft a reply"
_REVIEW = "You are a careful editor"
_IMPROVE = "You rewrite a draft"
_COMPARE = "You help someone decide"
_UPDATE = "You turn rough notes into a short weekly update"
_THEMES = "You sort feedback comments"
_DIGEST = "You write a short news digest"
_LETTER = "You explain an official letter"
_RECEIPTS = "You put receipts and invoices"
_TRANSLATE = "You translate a text"
_COMBINE = "You make one overview of several texts"

EXAMPLES = [
    Example(
        "meeting-notes",
        "Marcus spoke to the hall",
        None,
        {
            _NOTES: {
                "title": "Spring open day planning",
                "summary": "The open day is on Saturday 18 April, 10 to 3, with a budget of 1,200."
                " The hall, the food and parking are being arranged; the signs have no owner yet.",
                "decisions": [
                    "The open day is on Saturday 18 April, 10 to 3.",
                    "The total budget is 1,200.",
                ],
                "tasks": [
                    {
                        "task": "Pay the deposit for the hall",
                        "owner": "Marcus",
                        "due": "Friday 13 March",
                    },
                    {
                        "task": "Get two quotes from caterers",
                        "owner": "Priya",
                        "due": "Before the next meeting",
                    },
                    {"task": "Ask the school about parking", "owner": "Ana", "due": "This week"},
                    {"task": "Redo the signs with this year's date", "owner": "", "due": ""},
                ],
                "open_questions": [
                    "Who redoes the signs?",
                    "Do we want a raffle?",
                    "Can visitors use the school's parking?",
                ],
                "email": "Subject: Spring open day: what we agreed\n\nHi all,\n\nThanks for a good"
                " planning meeting. We agreed:\n\n- The open day is on Saturday 18 April, 10 to"
                " 3.\n- The budget is 1,200 in total.\n\nWho does what:\n\n- Marcus pays the hall"
                " deposit by Friday 13 March.\n- Priya gets two catering quotes before we meet"
                " again.\n- Ana asks the school about parking this week.\n\nThe signs still"
                " need someone: last year's have the old date on them. Could one of you"
                " take that?\n\nWe meet"
                " again on Tuesday 17 March at the same time.\n\nThank you all,",
            }
        },
    ),
    Example(
        "meeting-notes",
        "allotment",
        {
            "notes": "allotment committee, Sunday\n- water tank leaks again. Dev knows a plumber,"
            " will call monday\n- plot 14 empty since autumn -> offer to next on the waiting list."
            " agreed\n- fees stay the same next year, agreed\n- compost delivery? nobody knew the"
            " price",
            "about": "Allotment committee",
            "tone": "Friendly",
        },
        {
            _NOTES: {
                "title": "Allotment committee",
                "summary": "Plot 14 goes to the next person on the waiting list and fees stay the"
                " same. The leaking water tank is being looked at.",
                "decisions": [
                    "Plot 14 is offered to the next person on the waiting list.",
                    "Fees stay the same next year.",
                ],
                "tasks": [
                    {
                        "task": "Call the plumber about the water tank",
                        "owner": "Dev",
                        "due": "Monday",
                    },
                    {
                        "task": "Offer plot 14 to the next person on the list",
                        "owner": "",
                        "due": "",
                    },
                ],
                "open_questions": ["What does a compost delivery cost?", "Who offers plot 14?"],
                "email": "Subject: Allotment committee: plot 14, fees and the tank\n\nHi all,\n\n"
                "Two decisions from Sunday: plot 14 goes to the next person on the waiting list,"
                " and fees stay the same next year.\n\nDev calls a plumber about the water tank on"
                " Monday. We still need someone to offer plot 14, and a price for compost.\n\n"
                "Thank you,",
            }
        },
    ),
    Example(
        "reply-drafter",
        "40 chairs",
        None,
        {
            _REPLY: {
                "reply": "Hi Helen,\n\nI'm sorry about the missing and scratched chairs. The 6"
                " missing ones and 2 replacements go out tomorrow and will be with you by Thursday,"
                " so you'll have all 40 before Saturday.\n\nPlease keep the two scratched chairs,"
                " free of charge. You'll get the corrected invoice today.\n\nKind regards,",
                "check_before_sending": [
                    "Is delivery by Thursday confirmed? Her event is on Saturday the 14th.",
                    "Send the corrected invoice today, as promised.",
                ],
            }
        },
    ),
    Example(
        "reply-drafter",
        "swimming lessons",
        {
            "message": "Hello, my son is 5. Are there places in the swimming lessons after the"
            " holidays, and what do they cost? He can't swim yet. Thanks, Olu",
            "say": "yes, beginners on wednesdays 4pm, starts 14 jan. 8 lessons for 72",
            "tone": "Friendly",
            "length": "Short",
        },
        {
            _REPLY: {
                "reply": "Hi Olu,\n\nYes, there are places. Our beginners' group is on Wednesdays"
                " at 4 pm and starts on 14 January. The 8 lessons cost 72 in total, and it's fine"
                " that he can't swim yet.\n\nWould you like me to put him on the list?\n\n"
                "Best wishes,",
                "check_before_sending": ["Is the beginners' group right for a 5-year-old?"],
            }
        },
    ),
    Example(
        "weekly-update",
        "31 bookings",
        None,
        {
            _UPDATE: {
                "subject": "Online booking is live: 31 bookings so far",
                "update": "**I need a decision by Wednesday:** the printer quote is 640, we planned"
                " 500. Is that OK?\n\n**Done**\n\n- The new booking page went live on Tuesday: 31"
                " bookings so far, against 12 by phone last week.\n- Two people complained that the"
                " phone line was busy; both were called back.\n\n**Late**\n\n- The price list moves"
                " to next week, because Sam was away from Wednesday.\n\n**Next week**\n\n- Finish"
                " the price list\n- Train Jo on bookings",
                "left_out": [
                    "Why Sam was away: that's private.",
                    "Your dentist appointment on Thursday.",
                ],
            }
        },
    ),
    Example(
        "news-digest",
        "New missions and what they found",
        None,
        {
            _DIGEST: {
                "title": "The demo's digest, not real news",
                "summary": "The demo studio has no real AI, so this is an example of the layout."
                " The pages themselves were read.",
                "news": [
                    {
                        "headline": "An example headline",
                        "what_happened": "One or two sentences on what happened and why it"
                        " matters to you.",
                        "link": "https://www.nasa.gov/",
                    },
                    {
                        "headline": "A second example",
                        "what_happened": "Each item links to where it was found.",
                        "link": "https://www.nasa.gov/news/",
                    },
                ],
            }
        },
        seed=False,
    ),
    Example(
        "content-review",
        "collection of waste",
        None,
        {
            _REVIEW: {
                "verdict": "Not ready yet: the news that bins are emptied every two weeks is hidden"
                " in the middle, and people can't tell which week is theirs.",
                "problems": [
                    {
                        "severity": "Must fix",
                        "where": "commencing from the first week of next month",
                        "problem": "Readers can't tell the date, or which week is theirs.",
                        "fix": "Give the first date, and say how to look up your week.",
                    },
                    {
                        "severity": "Must fix",
                        "where": "contact the relevant department",
                        "problem": "Nobody knows who that is.",
                        "fix": "Name the team and give a phone number or address.",
                    },
                    {
                        "severity": "Should fix",
                        "where": "It has been decided that",
                        "problem": "The change comes after a long opening; many will stop reading.",
                        "fix": "Start with what changes: every two weeks instead of every week.",
                    },
                    {
                        "severity": "Nice to fix",
                        "where": "rather then weekly",
                        "problem": "Spelling.",
                        "fix": "rather than weekly",
                    },
                ],
                "works_well": ["The 7am deadline is clear."],
            },
            _IMPROVE: {
                "improved_text": "**Your bins: what changes from [first date]**\n\nDear"
                " resident,\n\nFrom [first date] we empty general waste bins every two weeks"
                " instead of every week. Recycling stays weekly.\n\n- Put your bin at"
                " the kerb by 7am.\n- Close the lid: we can't empty overfilled bins.\n\nNot sure"
                " which week is yours? Look at"
                " [web page] or call [team and phone number].",
                "left_for_you": [
                    "The first date of the new schedule",
                    "Where people can look up their week",
                    "The team to contact, with a phone number",
                ],
            },
        },
    ),
    Example(
        "compare-options",
        "Lakeside Hall",
        None,
        {
            _COMPARE: {
                "recommendation": "Lakeside Hall: it stays under 2,000, has a garden for activities"
                " and you can still cancel. The bus ride is its one real drawback.",
                "options": [
                    {
                        "option": "Lakeside Hall",
                        "pros": [
                            "1,400 with lunch",
                            "Big garden",
                            "Full refund until 30 days before",
                        ],
                        "cons": ["45 minutes by bus", "Only Thursday 11 June"],
                        "fit": "Strong",
                    },
                    {
                        "option": "The Print Works",
                        "pros": ["10 minutes' walk", "Free every weekday in June"],
                        "cons": [
                            "950 + 60 x 15 = 1,850",
                            "No outdoor space",
                            "50% deposit is lost",
                        ],
                        "fit": "Partly",
                    },
                    {
                        "option": "Our own office",
                        "pros": ["No rent", "Nobody has to travel"],
                        "cons": ["Tight for 60 people", "The 2nd floor has to be cleared"],
                        "fit": "Weak",
                    },
                ],
                "what_would_change_it": [
                    "If 11 June doesn't suit most people, then The Print Works is better.",
                    "If many can't take the bus, then a place you can walk to matters more.",
                ],
                "still_to_find_out": [
                    "What does a bus for 60 people cost?",
                    "Is the 15 a head from the caterer a firm price?",
                ],
            }
        },
    ),
    Example(
        "feedback-themes",
        "The microphone kept cutting out",
        None,
        {
            _THEMES: {
                "headline": "People loved the speaker and the content; the cold room, the sound and"
                " two hours without a break got in the way.",
                "themes": [
                    {
                        "theme": "The sound was bad",
                        "count": 3,
                        "feeling": "Negative",
                        "quotes": [
                            "couldn't hear anything at the back",
                            "The microphone kept cutting out",
                        ],
                    },
                    {
                        "theme": "The room was too cold",
                        "count": 2,
                        "feeling": "Negative",
                        "quotes": ["Room was way too cold!!"],
                    },
                    {
                        "theme": "Two hours is too long without a break",
                        "count": 2,
                        "feeling": "Negative",
                        "quotes": ["2 hours with no break is too much"],
                    },
                    {
                        "theme": "The speaker was very good",
                        "count": 2,
                        "feeling": "Positive",
                        "quotes": ["The speaker was brilliant, really clear"],
                    },
                    {
                        "theme": "The workshop was worth coming to",
                        "count": 2,
                        "feeling": "Positive",
                        "quotes": ["Great content, would come again"],
                    },
                ],
                "do_first": [
                    "Test the microphone from the back row (bad sound)",
                    "Heat the room an hour before (cold room)",
                    "Plan a break after 50 minutes (too long)",
                ],
                "one_offs": [
                    "Have coffee ready at the start",
                    "Parking was hard to find",
                    "Send the slides afterwards",
                    "Nice people and a good atmosphere",
                ],
                "comments_read": 14,
            }
        },
    ),
    Example(
        "explain-letter",
        "Westbrook Borough Council",
        None,
        {
            _LETTER: {
                "title": "Residents' parking permit renewal",
                "in_short": "The council says that your parking permit for zone C ends on 31 March."
                " To keep parking there, you renew it online by 24 March.",
                "answer": "For the car you sold, no. The letter says that no action is required"
                " if you no longer need a permit. For the car you still have, you do renew.",
                "what_to_do": [
                    {
                        "step": "Renew the permit online",
                        "by_when": "24 March",
                        "the_letter_says": "complete the application online no later than 24 March",
                    },
                    {
                        "step": "Upload a proof of address that is at most three months old",
                        "by_when": "24 March",
                        "the_letter_says": "upload proof of address dated within the last three"
                        " months",
                    },
                ],
                "costs": [
                    "85.00 for the first vehicle",
                    "140.00 for a second one",
                    "70.00 penalty for parking without a permit, 35.00 if paid within 14 days",
                ],
                "if_you_do_nothing": "The permit ends on 31 March, and parking in zone C can then"
                " cost a penalty of 70.00.",
                "not_clear": [
                    "Whether you should tell the council that the second car is sold. Ask Parking"
                    " Services."
                ],
            }
        },
        seed=False,
    ),
    Example(
        "receipts-table",
        "Single Westbrook - Harbour",
        None,
        {
            _RECEIPTS: {
                "title": "Receipts of March 2026",
                "receipts": [
                    {
                        "date": "2026-03-10",
                        "seller": "Print & Paper Ltd",
                        "what": "500 flyers A5",
                        "category": "Printing",
                        "amount": "78.00",
                        "currency": "EUR",
                        "tax": "",
                        "number": "2041",
                    },
                    {
                        "date": "2026-03-12",
                        "seller": "City Rail",
                        "what": "Train ticket, Westbrook to Harbour",
                        "category": "Travel",
                        "amount": "18.40",
                        "currency": "EUR",
                        "tax": "",
                        "number": "",
                    },
                    {
                        "date": "2026-03-12",
                        "seller": "Harbour Kitchen",
                        "what": "Lunch",
                        "category": "Food",
                        "amount": "15.50",
                        "currency": "EUR",
                        "tax": "1.41",
                        "number": "",
                    },
                ],
                "totals": ["EUR 111.90 in 3 receipts"],
                "check": [
                    "Print & Paper Ltd: the items add up to 68.00, but the total says 78.00",
                    "Harbour Kitchen: no currency is printed; EUR is taken from the others",
                ],
            }
        },
        seed=False,
    ),
    Example(
        "combine-texts",
        "Visit to the Harbour shop",
        None,
        {
            _COMBINE: {
                "title": "Visits to three shops",
                "in_short": "There are three visit notes. Sales went up in one shop and down in"
                " another. The card reader fails in two of the three, and that costs sales.",
                "answer": "The card reader. It failed in two shops, and at Harbour people left"
                " without buying.",
                "main_points": [
                    {
                        "point": "The card reader fails now and then",
                        "from": "Visit to the Harbour shop, Visit to the Station shop",
                    },
                    {
                        "point": "Sales are up since the new window",
                        "from": "Visit to the Harbour shop",
                    },
                    {
                        "point": "Sales are down 10% since the building works began in May",
                        "from": "Visit to the Station shop",
                    },
                ],
                "where_they_differ": [
                    "Harbour: two customers asked for opening on Sunday. Station: it was tried in"
                    " April and brought in almost nobody."
                ],
                "only_in_one": [
                    "Sam asks for a second person on Fridays at noon (Visit to the Mill Road shop)"
                ],
                "not_covered": ["How many sales were lost because of the card reader"],
            }
        },
        seed=False,
    ),
    Example(
        "translate-text",
        "autumn bake sale",
        None,
        {
            _TRANSLATE: {
                "title": "Autumn bake sale",
                "translation": "Hola a todos:\n\nNuestra venta de pasteles de otoño es el sábado"
                " 10 de octubre, de 9 a 12, en el patio del colegio. Todavía nos falta gente para"
                " el puesto de café entre las 10 y las 11, y unos cuantos pasteles más. Sin frutos"
                " secos, por favor, porque dos niños tienen alergia.\n\nPodéis dejar el pastel"
                " antes de las 8:45. Si llueve a cántaros, nos vamos al gimnasio.\n\n¡Nos vemos"
                " allí!\nDana",
                "choices": [
                    {
                        "original": "rains cats and dogs",
                        "translated": "llueve a cántaros",
                        "why": "The usual saying in Spanish for heavy rain",
                    },
                    {
                        "original": "drop your cake off",
                        "translated": "Podéis dejar el pastel",
                        "why": "Informal plural, as is usual in Spain among parents",
                    },
                ],
            }
        },
        seed=False,
    ),
    Example(
        "summarize-and-approve",
        "travel budget. We are 18% over",
        None,
        {
            "Summarize the text": {
                "title": "New rules for the travel budget",
                "summary": "Travel is 18% over plan this quarter. Trips are booked at least three"
                " weeks ahead from now on, and the March visits become video calls.",
                "key_points": [
                    "Travel is 18% over plan, mostly because of late bookings",
                    "The visits in March become video calls",
                    "The trade fair in May stays",
                ],
                "actions": [
                    "Dana sends the new travel rules by Friday",
                    "Tell Dana this week if you already booked something for March",
                ],
            }
        },
    ),
]


def answer_for(prompt: str) -> Any:
    """The answer of the example this prompt is about, or None."""
    for e in EXAMPLES:
        if e.key in prompt:
            for words, answer in e.answers.items():
                if words in prompt:
                    return answer
    return None
