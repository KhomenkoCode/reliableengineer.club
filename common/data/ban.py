from dataclasses import dataclass


@dataclass
class BanReason:
    name: str
    description: str
    min_duration: int = 1


PROGRESSIVE_BAN_DAYS = [0, 3, 10, 30, 90, 365]  # in case of 0 it takes "min_duration" from ban reason

TEMPORARY_BAN_REASONS = {
    "flame": BanReason(
        name="Cooling-off ban for flame wars",
        description="Looks like it's time to close the internet and touch grass. "
                    "The Club's values talk about lightness, openness and respect for others for a reason. "
                    "This is no place for flames, fights or passive aggression. We're for constructive dialogue.",
        min_duration=1
    ),
    "useless": BanReason(
        name="Useless negative comments",
        description="The Club rules say we don't like useless negative comments here, "
                    "the kind that add nothing to the discussion and only spread hate and provoke fights. "
                    "We're giving you time to reread them and rethink your behavior going forward.",
        min_duration=2
    ),
    "aggression": BanReason(
        name="Aggression and hate",
        description="The Club isn't Twitter; we don't accept aggressive talk, trolling "
                    "or passive aggression here. We recommend rereading the Club's values. "
                    "Repeat bans get progressively longer.",
        min_duration=5
    ),
    "insult": BanReason(
        name="Insults",
        description="Instead of a constructive dialogue, you got personal and insulted the other person. "
                    "That's not how we do things here, even if “he started it”.",
        min_duration=7
    ),
    "spam": BanReason(
        name="Spam",
        description="Repetitive posts, aggressive self-promotion and attempts to dodge moderation "
                    "aren't the best way to get attention. Take a break and think it over.",
        min_duration=2
    ),
    "disrespect": BanReason(
        name="Disrespect for the Club or its moderators",
        description="If you dislike the Club and the people who keep it running that much, maybe you should find "
                    "another place where your creativity can shine? The internet has plenty of communities.",
        min_duration=5
    ),
}

PERMANENT_BAN_REASONS = {
    "vibe": BanReason(
        name="Vibes didn't match",
        description="Unfortunately, your behavior, way of talking or actions don't fit the overall atmosphere "
                    "and values of our community. We work to keep a friendly, open and constructive "
                    "space where people feel comfortable sharing personal experience and discussing things without "
                    "bores and trolls from the outside internet. So we've decided to say goodbye. "
                    "Thanks for your time, but this isn't the place for you.",
    ),
    "complaints": BanReason(
        name="Numerous complaints from members",
        description="We received a critical number of complaints from other members about your "
                    "behavior or actions. The moderators reviewed your profile and decided to say goodbye. "
                    "The good you bring to the Club doesn't outweigh the negativity you bring with you. "
                    "Thanks for your time, but our paths part here."
    ),
    "multiple_violations": BanReason(
        name="Repeated rule violations",
        description="You repeatedly broke our community rules despite our warnings and requests. "
                    "The moderators reviewed your profile and decided to say goodbye. "
                    "Your usefulness to the Club doesn't outweigh the problems you cause. "
                    "Thanks for your time, but our paths part here."
    ),
    "excitement": BanReason(
        name="Not enthusiastic enough",
        description="You clearly don't like the Club, and the Club clearly doesn't like you. "
                    "It wasn't a match, but oh well, it happens. "
                    "We don't want you to suffer in our Club, so let's just part ways."
    ),
}

PERMANENT_BAN_DAYS = 9999
