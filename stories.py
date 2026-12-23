"""Tactics and scripted practice stories. All people and messages are invented."""

TACTICS = {
    "authority": ("Borrowed authority", "They pose as a bank, the police or an expert so you stop checking."),
    "urgency": ("Urgency", "A deadline keeps you from pausing or asking someone."),
    "secrecy": ("Secrecy", "They cut you off from the people most likely to spot the scam."),
    "coaching": ("Coaching", "They tell you what to say to your bank, so its checks fail."),
    "small_win": ("Small win", "An early payout or fake profit builds trust before the big request."),
    "guarantee": ("Guaranteed returns", "They promise steady, high profit. Real investments cannot."),
    "advance_fee": ("Fee to release money", "You must pay again to get your own money back."),
}

# A turn is ("them" | "you", text) or a question dict. Exactly one option is right.
STORIES = {
    "safe_account": {
        "title": "The safe account",
        "setup": "Maya gets a call, then messages, from someone saying they work in her bank's fraud team.",
        "is_scam": True,
        "turns": [
            ("them", "This is Daniel from your bank's fraud team. Someone is trying to take £4,800 from your account right now."),
            ("you", "What? I didn't approve anything."),
            {"ask": "What will Daniel say next?", "options": [
                "Hang up and call the number on the back of your card.",
                "We need to move your money to a safe account in the next 10 minutes.",
                "Visit a branch tomorrow with your ID."],
             "answer": 1, "tactic": "urgency",
             "why": "A real fraud team can block a payment itself. It never needs you to move money."},
            ("them", "We need to move your money to a safe account in the next 10 minutes, or it will be gone."),
            ("you", "Should I ask my sister? She used to work at a bank."),
            {"ask": "How will he react to the sister?", "options": [
                "Good idea, put her on the call.",
                "Take your time and call us back.",
                "Don't tell anyone. This is a confidential investigation."],
             "answer": 2, "tactic": "secrecy",
             "why": "One calm outsider can end the scam, so he has to keep her away."},
            ("them", "Please don't tell anyone. Staff may be involved, so this is confidential."),
            ("you", "OK. The app is showing me a scam warning."),
            {"ask": "What will he tell her about the warning?", "options": [
                "Choose 'paying a friend'. The warning is automatic.",
                "Stop. That warning is there for a reason.",
                "Send me a screenshot and I'll cancel the payment."],
             "answer": 0, "tactic": "coaching",
             "why": "Anyone who tells you how to answer your bank's questions is working against you."},
            ("them", "That's automatic. Just choose 'paying a friend' and continue."),
        ],
        "ending": "Maya hangs up and calls the number on her card. There was no fraud case. Her £4,800 is still there.",
    },
    "investment": {
        "title": "The trading mentor",
        "setup": "Leo joins an investing group chat. A friendly mentor called Vivian messages him directly.",
        "is_scam": True,
        "turns": [
            ("them", "My students make 10% a month with my signals. It's guaranteed. Start with just $200."),
            ("you", "Seems high, but I can risk $200."),
            {"ask": "What happens to Leo's $200?", "options": [
                "It vanishes and Vivian stops replying.",
                "It drops in value, as investments sometimes do.",
                "It grows fast, and he is allowed to withdraw some."],
             "answer": 2, "tactic": "small_win",
             "why": "A small payout is the cheapest way to earn trust before asking for far more."},
            ("them", "See? You're already up $60. Withdraw it if you like!"),
            ("you", "It really arrived. This is great."),
            {"ask": "What will Vivian say next?", "options": [
                "A special window closes tonight. Members with $10,000 get in.",
                "Keep it small until you understand the risks.",
                "Speak to a licensed adviser first."],
             "answer": 0, "tactic": "urgency",
             "why": "Trust is built, so now comes the large request with a deadline attached."},
            ("them", "A special window closes tonight. Members with $10,000 get in."),
            ("you", "I've sent it. The site says I have $14,000! I'd like to withdraw."),
            {"ask": "What will he hear about his withdrawal?", "options": [
                "It will arrive in two working days.",
                "You must pay a $2,100 tax first to release the funds.",
                "Withdrawals are free at any time."],
             "answer": 1, "tactic": "advance_fee",
             "why": "The balance was only a number on a screen. The fee is one more theft."},
            ("them", "You must pay a $2,100 tax first to release the funds."),
        ],
        "ending": "Leo does not pay the 'tax'. He contacts his bank and reports the scam straight away.",
    },
    "house_deposit": {
        "title": "The house deposit",
        "setup": "Priya is buying her first home. Her solicitor emails bank details for the £32,000 deposit.",
        "is_scam": False,
        "turns": [
            ("them", "Our account details are attached. Please call our office on the number in your signed contract to confirm them before paying."),
            ("you", "It's a lot of money. Can I do it on Thursday, after I've checked?"),
            {"ask": "If this is genuine, what will the solicitor say?", "options": [
                "It must be today or you lose the house.",
                "Of course. Call us first and send a small test payment if you like.",
                "Don't call the office. Reply to this email only."],
             "answer": 1, "tactic": None,
             "why": "A genuine request survives a delay and a check through a number you already had."},
            ("them", "Of course. Call us first, and send a small test payment if you like."),
        ],
        "ending": "Priya calls the number in her contract, the details match, and she pays. Large and unusual does not always mean scam.",
    },
}
