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
    seed: bool = True  # False: not run by itself at the start (it would open a real web page)


_NOTES = "You turn rough meeting notes"
_REPLY = "You draft a reply"
_REVIEW = "You are a careful editor"
_IMPROVE = "You rewrite a draft"
_COMPARE = "You help someone decide"
_UPDATE = "You turn rough notes into a short weekly update"
_THEMES = "You sort feedback comments"
_DIGEST = "You write a short news digest"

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
