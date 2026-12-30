"""The Unwritten Thread: finite, catch-up-friendly New Year 2027 event."""
from __future__ import annotations

import asyncio
import datetime as dt
import logging
import random
import secrets
from collections import Counter

import discord
from discord.ext import commands, tasks

from classes.items import ItemType
from utils.checks import is_gm

log = logging.getLogger(__name__)
UTC = dt.timezone.utc
START = dt.datetime(2026, 12, 30, tzinfo=UTC)
CLOSE = dt.datetime(2027, 1, 4, tzinfo=UTC)
# Surprise times chosen once, then kept stable across reloads and shards.
UNLOCK = (
    dt.datetime(2026, 12, 30, 0, 44, tzinfo=UTC),
    dt.datetime(2026, 12, 31, 12, 21, tzinfo=UTC),
    dt.datetime(2027, 1, 1, 19, 36, tzinfo=UTC),
)
EVENT = 2027
ANNOUNCE_CHANNEL = 1323388537734828122
LIFECYCLE_CHANNEL = 1404885918959140985
EVENT_ROLE = 1405909212424306729
MAIN_GUILD = 1323388333589528638
FIRST_FINISH_LOCK = 2027010402
TRIAL_TITLES = ("The Severing", "The Weaving", "The Destiny")
ROMANS = ("I", "II", "III")
# Four questions per chapter, followed by its original fifth ritual.
# Non-Greek sources: University of Turin (Janus), Todai-ji/JNTO (Joya no Kane),
# Library of Congress (Nian), French Ministry of Culture (Akitu),
# Fitzwilliam Museum/University of Cambridge (Jamshid and Nowruz).
QUIZZES = (
    (
        ("Which river in the Greek Underworld is associated with forgetting one's former life?",
         ("Styx", "Acheron", "Lethe", "Phlegethon"), 2,
         "Its name is associated with forgetfulness and oblivion."),
        ("Which musician entered the Underworld hoping to bring Eurydice back?",
         ("Orpheus", "Amphion", "Linus", "Arion"), 0,
         "His music softened even Hades, but he was forbidden to look back."),
        ("Which Roman deity of doorways and beginnings gave his name to January?",
         ("Saturn", "Janus", "Mercury", "Mars"), 1,
         "He is often depicted with two faces looking in opposite directions."),
        ("In Japan's Buddhist New Year's Eve tradition Joya no Kane, how many times are temple bells traditionally rung?",
         ("12", "48", "100", "108"), 3,
         "The number represents the worldly desires traditionally described in Buddhism."),
    ),
    (
        ("Who challenged Athena to a weaving contest and was transformed into a spider?",
         ("Ariadne", "Arachne", "Atalanta", "Alcmene"), 1,
         "The name of a group of eight-legged creatures recalls hers."),
        ("What did Ariadne give Theseus to help him escape the Labyrinth?",
         ("A golden apple", "A bronze mirror", "A ball of thread", "A winged sandal"), 2,
         "The gift helped him trace his way back to the entrance."),
        ("In Chinese Lunar New Year folklore, what beast is said to fear red decorations and loud noises?",
         ("Nian", "Qilin", "Baku", "Mimic"), 0,
         "Its name is also associated with the word for year."),
        ("In Norse mythology, what are the fate-shaping figures associated with Urdr, Verdandi and Skuld called?",
         ("Valkyries", "Disir", "Sibyls", "Norns"), 3,
         "They are connected with Yggdrasil and the destinies of mortals."),
    ),
    (
        ("Which Trojan prophetess was cursed so that her true prophecies would not be believed?",
         ("Andromache", "Helen", "Cassandra", "Hecuba"), 2,
         "Apollo gave her the gift of prophecy; the people of Troy ignored her warnings."),
        ("Which Greek hero was offered the choice between a long obscure life and a short life of everlasting glory?",
         ("Achilles", "Theseus", "Perseus", "Diomedes"), 0,
         "His mother Thetis tells him of these two destinies in the Iliad."),
        ("Which god was central to ancient Babylon's Akitu New Year celebrations, when the year's destinies were determined?",
         ("Anubis", "Marduk", "Teshub", "Osiris"), 1,
         "He was the patron god of Babylon and champion in the Enuma Elish."),
        ("According to the Persian Shahnameh, which mythical king is linked to the founding of Nowruz?",
         ("Cyrus", "Rostam", "Zahhak", "Jamshid"), 3,
         "The epic describes his magnificent throne being lifted heavenward on the New Day."),
    ),
)


def quiz_options(user_id, chapter, step):
    question, answers, correct, hint = QUIZZES[chapter][step]
    indices = list(range(len(answers)))
    random.Random(f"{EVENT}:{user_id}:{chapter}:{step}").shuffle(indices)
    return [(answers[i], f"quiz:{step}:{i}", discord.ButtonStyle.secondary) for i in indices]

WEAPON_NAME = "Weaver of 2027"
WEAPON_DAMAGE = 101
WEAPON_TYPE = ItemType.Wand
RARITIES = ("divine", "fortune", "legendary")
ART_URLS = {
    "atropos": "https://i.imgur.com/UbrDZ46.png",
    "clotho": "https://i.imgur.com/S7jPjDN.png",
    "complete": "https://i.imgur.com/Z9r5uNE.png",
    "banner": "https://i.imgur.com/GP2zw1x.png",
    "lachesis": "https://i.imgur.com/aRdhmAs.png",
}

PAST = {"defeat": "a defeat", "grudge": "a grudge", "regret": "a regret"}
DESTINIES = {
    "glory": "May your courage shine brighter than the stars of Olympus.",
    "knowledge": "May each question lead you to a wisdom worthy of Athena.",
    "discovery": "May unfamiliar shores become the beginning of your greatest stories.",
}
CHAPTERS = ("Atropos", "Clotho", "Lachesis")
# The roll is determined and committed first; narration never changes the odds.
TRIAL_REVEALS = (
    (
        "Atropos draws her silver shears across the thread. **The Severing is complete!** She casts the dice of fate…",
        "“The past no longer holds you,” Atropos whispers. **Trial I complete.** The dice tumble beneath her blade…",
        "With one decisive snip, Atropos frees you from yesterday. **Congratulations, hero!** Let the Fates roll your reward…",
    ),
    (
        "Clotho smiles as the final symbol falls into place. **The Weaving is complete!** Her spindle turns, and the dice begin to roll…",
        "“You have woven the pattern correctly!” Clotho laughs. **Trial II complete.** She sends the dice spinning across the loom…",
        "The thread glows between Clotho's fingers. **Congratulations, weaver!** Let the Fates reveal your reward…",
    ),
    (
        "Lachesis measures your shining thread and nods. **The Destiny is complete!** She casts the final dice of fate…",
        "“Your future is yours to write,” Lachesis declares. **Trial III complete.** The dice tumble at your feet…",
        "Lachesis blesses the destiny you have chosen. **Congratulations, hero!** The last roll of the Moirai begins…",
    ),
)
CRATE_REVEALS = (
    {
        "divine": ("The gods themselves have noticed you. A **Divine crate** is yours!", "A ray of Olympus cuts through the old thread. You earned a **Divine crate**!", "The shears shine with divine light! Receive your **Divine crate**."),
        "fortune": ("Atropos cuts a path through misfortune. A **Fortune crate** is yours!", "Luck follows the thread you have freed. You earned a **Fortune crate**!", "The dice land on a lucky weave: a **Fortune crate**!"),
        "legendary": ("A legend begins with the courage to let go. You earned a **Legendary crate**!", "The thread of an ancient hero gleams. Receive a **Legendary crate**!", "Atropos names your resolve legendary. A **Legendary crate** is yours!"),
    },
    {
        "divine": ("A divine strand glitters in Clotho's loom. You earned a **Divine crate**!", "Clotho weaves a spark from Olympus itself: a **Divine crate**!", "The spindle glows with the gods' favor. Receive your **Divine crate**."),
        "fortune": ("Golden threads of luck wind around the spindle. A **Fortune crate** is yours!", "Clotho spins a little good fortune into your story. You earned a **Fortune crate**!", "The pattern is woven with luck. Receive your **Fortune crate**."),
        "legendary": ("Clotho weaves a tale worthy of the ancient heroes. A **Legendary crate** is yours!", "The loom remembers your cleverness. You earned a **Legendary crate**!", "A legendary pattern emerges from the thread. Receive your **Legendary crate**."),
    },
    {
        "divine": ("Your destiny catches the light of Olympus. You earned a **Divine crate**!", "Even the gods pause as Lachesis reveals your roll: a **Divine crate**!", "Your future shines with divine possibility. Receive your **Divine crate**."),
        "fortune": ("Lachesis measures a future rich in luck. A **Fortune crate** is yours!", "Fortune favors your chosen path. You earned a **Fortune crate**!", "The scales tip toward good fortune. Receive your **Fortune crate**."),
        "legendary": ("Lachesis sees a legend yet unwritten. You earned a **Legendary crate**!", "The final thread carries the promise of greatness. A **Legendary crate** is yours!", "Your story is destined for the songs of heroes. Receive your **Legendary crate**."),
    },
)


def reward_notice(chapter, rarity, previous=0, winner=False):
    message = (
        secrets.choice(TRIAL_REVEALS[chapter]) + "\n\n"
        + secrets.choice(CRATE_REVEALS[chapter][rarity])
        + "\n*Added to your crate inventory.*"
    )
    if previous:
        message += f"\nYour {previous} previously earned crate(s) were also credited."
    if chapter == 2:
        message += "\nAll three trials complete!"
        if winner:
            message += " **You are the first hero to complete the thread!** A very special weapon and token of the year spent awaits you on January 4."
        else:
            message += " You have earned all three of your crates."
    return message


def now():
    return dt.datetime.now(UTC)


def discord_time(value):
    return f"<t:{int(value.timestamp())}:F>"


def roll_crate():
    """Equal, independent random roll for each successfully completed trial."""
    return secrets.choice(RARITIES)


def reward_counts(row):
    """Only durable rolls are payable; reject corruption rather than rerolling."""
    rolls = list(row["reward_rolls"] or [])
    if len(rolls) != row["progress"] or any(roll not in RARITIES for roll in rolls):
        raise ValueError("Invalid stored event rewards")
    counts = Counter(rolls)
    return tuple(counts[rarity] for rarity in RARITIES)


def outstanding_rolls(row):
    reward_counts(row)
    awarded = row["crates_awarded"]
    if not isinstance(awarded, int) or not 0 <= awarded <= row["progress"]:
        raise ValueError("Invalid stored event crate receipt")
    return list(row["reward_rolls"] or [])[awarded:]


async def award_crates(conn, user_id, rolls):
    """Credit only stored, validated rolls within the caller's transaction."""
    if any(roll not in RARITIES for roll in rolls):
        raise ValueError("Invalid crate rarity")
    if not rolls:
        return
    counts = Counter(rolls)
    updated = await conn.fetchval("""
        UPDATE profile
        SET crates_divine=coalesce(crates_divine,0)+$2,
            crates_fortune=coalesce(crates_fortune,0)+$3,
            crates_legendary=coalesce(crates_legendary,0)+$4
        WHERE "user"=$1 RETURNING "user"
    """, user_id, *(counts[rarity] for rarity in RARITIES))
    if updated is None:
        raise ValueError("Missing profile during crate award")


def chapter_open(chapter, when):
    return 0 <= chapter < 3 and UNLOCK[chapter] <= when < CLOSE


def attachment(embed, name):
    url = ART_URLS.get(name)
    if url:
        embed.set_image(url=url)
    return None


class ThreadView(discord.ui.View):
    def __init__(self, cog, user_id, options, expected, *, launch=False):
        super().__init__(timeout=300)
        self.cog, self.user_id, self.expected = cog, user_id, expected
        self.launch = launch
        for label, value, style in options:
            button = discord.ui.Button(label=label, style=style)
            async def clicked(interaction, choice=value):
                await self.choose(interaction, choice)
            button.callback = clicked
            self.add_item(button)

    async def interaction_check(self, interaction):
        if interaction.user.id != self.user_id:
            await interaction.response.send_message(
                "This thread belongs to another hero. Open your own with the event command.",
                ephemeral=True,
            )
            return False
        return True

    async def choose(self, interaction, choice):
        if self.launch:
            await interaction.response.defer(ephemeral=True, thinking=True)
        else:
            await interaction.response.defer()
        try:
            notice = None
            if choice != "refresh":
                notice = await self.cog.advance(self.user_id, self.expected, choice)
            embed, view, file = await self.cog.render(self.user_id, notice)
            if self.launch:
                kwargs = {"embed": embed, "view": view}
                if file:
                    kwargs["attachments"] = [file]
                await interaction.edit_original_response(**kwargs)
            else:
                await interaction.edit_original_response(
                    embed=embed, view=view, attachments=[file] if file else []
                )
            self.stop()
        except Exception:
            log.exception("New Year interaction failed")
            await interaction.followup.send(
                "The thread could not be updated. Please reopen the event to check your saved progress.",
                ephemeral=True,
            )


class NewYear(commands.Cog):
    """The three Moirai guide heroes into 2027."""

    def __init__(self, bot):
        self.bot = bot
        self.announce_lock = asyncio.Lock()
        self.announce_tasks = set()

    async def cog_load(self):
        # Serialize additive setup across shard processes. No balances are touched.
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute("SELECT pg_advisory_xact_lock(2027010401)")
                await conn.execute("SELECT pg_advisory_xact_lock($1)", FIRST_FINISH_LOCK)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS eoo_newyear_threads (
                        event_year integer NOT NULL,
                        user_id bigint NOT NULL,
                        progress smallint NOT NULL DEFAULT 0 CHECK (progress BETWEEN 0 AND 3),
                        past_choice text,
                        destiny text,
                        earned_at timestamptz NOT NULL DEFAULT now(),
                        paid_at timestamptz,
                        paid_by bigint,
                        reward_rolls text[],
                        crates_awarded smallint NOT NULL DEFAULT 0,
                        quiz_step smallint NOT NULL DEFAULT 0 CHECK (quiz_step BETWEEN 0 AND 4),
                        weapon_item_id bigint,
                        PRIMARY KEY (event_year, user_id)
                    )
                """)
                await conn.execute("""
                    ALTER TABLE eoo_newyear_threads
                    ADD COLUMN IF NOT EXISTS reward_rolls text[],
                    ADD COLUMN IF NOT EXISTS crates_awarded smallint NOT NULL DEFAULT 0,
                    ADD COLUMN IF NOT EXISTS quiz_step smallint NOT NULL DEFAULT 0,
                    ADD COLUMN IF NOT EXISTS weapon_item_id bigint
                """)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS eoo_newyear_winner (
                        event_year integer PRIMARY KEY,
                        user_id bigint NOT NULL,
                        completed_at timestamptz NOT NULL
                    )
                """)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS eoo_newyear_announcements (
                        event_year integer NOT NULL,
                        user_id bigint NOT NULL,
                        chapter smallint NOT NULL CHECK (chapter BETWEEN 1 AND 3),
                        completed_at timestamptz NOT NULL,
                        is_first boolean NOT NULL DEFAULT false,
                        attempts integer NOT NULL DEFAULT 0,
                        sent_at timestamptz,
                        message_id bigint,
                        PRIMARY KEY (event_year, user_id, chapter)
                    )
                """)
                await conn.execute("""
                    CREATE TABLE IF NOT EXISTS eoo_newyear_lifecycle (
                        event_year integer NOT NULL,
                        notice smallint NOT NULL CHECK (notice BETWEEN 1 AND 4),
                        unlock_at timestamptz NOT NULL,
                        attempts integer NOT NULL DEFAULT 0,
                        sent_at timestamptz,
                        message_id bigint,
                        PRIMARY KEY(event_year,notice)
                    )
                """)
                for notice, unlock_at in enumerate((*UNLOCK, CLOSE), 1):
                    await conn.execute("""
                        INSERT INTO eoo_newyear_lifecycle(event_year,notice,unlock_at)
                        VALUES($1,$2,$3) ON CONFLICT(event_year,notice) DO NOTHING
                    """, EVENT, notice, unlock_at)
                # If an earlier version already recorded completions, establish
                # the earliest saved finisher. No backdated trial notices are invented.
                await conn.execute("""
                    INSERT INTO eoo_newyear_winner(event_year,user_id,completed_at)
                    SELECT event_year,user_id,earned_at FROM eoo_newyear_threads
                    WHERE event_year=$1 AND progress=3
                    ORDER BY earned_at,user_id LIMIT 1
                    ON CONFLICT(event_year) DO NOTHING
                """, EVENT)
                # Only unpaid rows created by the earlier draft are migrated.
                # Historical paid rows remain untouched and are never awarded twice.
                legacy = await conn.fetch("""
                    SELECT event_year,user_id,progress FROM eoo_newyear_threads
                    WHERE event_year=$1 AND reward_rolls IS NULL AND paid_at IS NULL
                    FOR UPDATE
                """, EVENT)
                for row in legacy:
                    rolls = [roll_crate() for _ in range(row["progress"])]
                    await conn.execute("""
                        UPDATE eoo_newyear_threads SET reward_rolls=$3
                        WHERE event_year=$1 AND user_id=$2 AND reward_rolls IS NULL
                    """, EVENT, row["user_id"], rolls)
                # Paid rows from the older GM-only implementation already received
                # every earned crate. Mark the receipt without touching balances.
                await conn.execute("""
                    UPDATE eoo_newyear_threads SET crates_awarded=progress
                    WHERE event_year=$1 AND paid_at IS NOT NULL AND crates_awarded<progress
                """, EVENT)
                # Same official profile fields used by the Crates cog.
                await conn.execute("""
                    ALTER TABLE profile
                    ADD COLUMN IF NOT EXISTS crates_fortune bigint DEFAULT 0,
                    ADD COLUMN IF NOT EXISTS crates_divine bigint DEFAULT 0
                """)
        if not self.announcement_loop.is_running():
            self.announcement_loop.start()

    async def cog_unload(self):
        if self.announcement_loop.is_running():
            self.announcement_loop.cancel()
        for task in tuple(self.announce_tasks):
            task.cancel()

    async def announce_after_commit(self, user_id, chapter):
        try:
            await self.announce_one(user_id, chapter)
        except Exception:
            log.exception("New Year trial completed; announcement remains pending")

    def announcement_text(self, row):
        chapter = row["chapter"] - 1
        completed = f"<t:{int(row['completed_at'].timestamp())}:T>"
        text = (
            f"🧵 **The Unwritten Thread** — <@{row['user_id']}> has completed "
            f"**Trial {ROMANS[chapter]}: {CHAPTERS[chapter]} — {TRIAL_TITLES[chapter]}** "
            f"({chapter + 1}/3) at {completed}!"
        )
        if row["is_first"]:
            text += "\n🏆 **The first hero to finish all three trials!**"
        elif chapter == 2:
            text += "\n✨ Their new thread is complete!"
        return text

    async def announcement_channel(self):
        channel = self.bot.get_channel(ANNOUNCE_CHANNEL)
        if channel is None:
            channel = await self.bot.fetch_channel(ANNOUNCE_CHANNEL)
        if getattr(channel, "id", None) != ANNOUNCE_CHANNEL or getattr(getattr(channel, "guild", None), "id", None) != MAIN_GUILD:
            raise RuntimeError("New Year announcement channel does not match the official EoO guild")
        return channel

    async def announce_one(self, user_id=None, chapter=None):
        # Durable outbox; each successful trial creates one unique announcement.
        # Row-locking prevents different shards from sending simultaneously.
        async with self.announce_lock:
            async with self.bot.pool.acquire() as conn:
                async with conn.transaction():
                    row = await conn.fetchrow("""
                        SELECT * FROM eoo_newyear_announcements
                        WHERE event_year=$1 AND sent_at IS NULL
                        AND ($2::bigint IS NULL OR user_id=$2)
                        AND ($3::smallint IS NULL OR chapter=$3)
                        ORDER BY completed_at,user_id,chapter LIMIT 1
                        FOR UPDATE SKIP LOCKED
                    """, EVENT, user_id, chapter)
                    if not row:
                        return False
                    content = self.announcement_text(row)
                    channel = None
                    try:
                        channel = await self.announcement_channel()
                        # If a prior HTTP attempt was ambiguous, look for the
                        # exact bot message before resending. No mentions/pings.
                        msg = None
                        if row["attempts"]:
                            try:
                                async for recent in channel.history(limit=100, after=row["completed_at"]-dt.timedelta(seconds=5)):
                                    if recent.author.id == self.bot.user.id and recent.content == content:
                                        msg = recent
                                        break
                            except discord.Forbidden:
                                log.warning("Cannot check announcement history; retrying send")
                        if msg is None:
                            msg = await channel.send(content, allowed_mentions=discord.AllowedMentions.none())
                    except Exception:
                        log.exception("New Year trial announcement pending; will retry")
                        await conn.execute("""
                            UPDATE eoo_newyear_announcements SET attempts=attempts+1
                            WHERE event_year=$1 AND user_id=$2 AND chapter=$3
                        """, EVENT, row["user_id"], row["chapter"])
                        return False
                    await conn.execute("""
                        UPDATE eoo_newyear_announcements SET sent_at=now(),message_id=$4
                        WHERE event_year=$1 AND user_id=$2 AND chapter=$3
                    """, EVENT, row["user_id"], row["chapter"], msg.id)
                    return True

    def lifecycle_text(self, notice):
        mention = f"<@&{EVENT_ROLE}>"
        if notice == 4:
            return (mention + " 🧵 **The Unwritten Thread has ended!** "
                    "The Moirai have sealed the tapestry of 2027. Thank you to every hero who took part. "
                    "The first hero to complete all three trials will receive their special weapon.")
        chapter = notice - 1
        lines = (
            "Atropos raises her silver shears. Face the past and decide what to leave behind.",
            "Clotho sets her spindle in motion. Weave your knowledge into the thread of a new year.",
            "Lachesis measures your fate. The final trial is open; who will be first to complete the thread?",
        )
        return (mention + f" 🧵 **Trial {ROMANS[chapter]}: {CHAPTERS[chapter]} — {TRIAL_TITLES[chapter]} is now open!**\n"
                + lines[chapter] + "\nUse `$newyear` to begin or continue your private thread. "
                + "All earlier unlocked trials remain available until the event closes.")

    async def lifecycle_notice(self):
        if now() < START:
            return False
        async with self.announce_lock:
            async with self.bot.pool.acquire() as conn:
                async with conn.transaction():
                    # Never ping missed start announcements after the event closed.
                    row = await conn.fetchrow("""
                        SELECT * FROM eoo_newyear_lifecycle
                        WHERE event_year=$1 AND sent_at IS NULL AND unlock_at<=$2
                        AND (($2<$3 AND notice<4) OR ($2>=$3 AND notice=4))
                        ORDER BY notice LIMIT 1 FOR UPDATE SKIP LOCKED
                    """, EVENT, now(), CLOSE)
                    if not row:
                        return False
                    content = self.lifecycle_text(row["notice"])
                    try:
                        channel = self.bot.get_channel(LIFECYCLE_CHANNEL) or await self.bot.fetch_channel(LIFECYCLE_CHANNEL)
                        if getattr(channel,"id",None)!=LIFECYCLE_CHANNEL or getattr(getattr(channel,"guild",None),"id",None)!=MAIN_GUILD:
                            raise RuntimeError("New Year lifecycle channel does not match official guild")
                        msg = None
                        if row["attempts"]:
                            try:
                                async for recent in channel.history(limit=100, after=row["unlock_at"]-dt.timedelta(seconds=5)):
                                    if recent.author.id == self.bot.user.id and recent.content == content:
                                        msg = recent
                                        break
                            except discord.Forbidden:
                                log.warning("Cannot check lifecycle announcement history")
                        if msg is None:
                            msg = await channel.send(content, allowed_mentions=discord.AllowedMentions(
                                everyone=False, users=False, roles=[discord.Object(id=EVENT_ROLE)], replied_user=False))
                    except Exception:
                        log.exception("New Year trial opening/closing announcement pending")
                        await conn.execute("""
                            UPDATE eoo_newyear_lifecycle SET attempts=attempts+1
                            WHERE event_year=$1 AND notice=$2
                        """, EVENT, row["notice"])
                        return False
                    await conn.execute("""
                        UPDATE eoo_newyear_lifecycle SET sent_at=now(),message_id=$3
                        WHERE event_year=$1 AND notice=$2
                    """, EVENT, row["notice"], msg.id)
                    return True

    @tasks.loop(seconds=60)
    async def announcement_loop(self):
        try:
            for _ in range(4):
                if not await self.lifecycle_notice():
                    break
            for _ in range(20):
                if not await self.announce_one():
                    break
        except Exception:
            log.exception("New Year announcement retry loop failed")

    @announcement_loop.before_loop
    async def before_announcement_loop(self):
        await self.bot.wait_until_ready()

    async def read(self, user_id):
        async with self.bot.pool.acquire() as conn:
            exists = await conn.fetchval(
                'SELECT 1 FROM profile WHERE "user"=$1', user_id
            )
            row = await conn.fetchrow(
                """SELECT t.*, coalesce(w.user_id=t.user_id,false) AS is_winner
                FROM eoo_newyear_threads t LEFT JOIN eoo_newyear_winner w ON w.event_year=t.event_year
                WHERE t.event_year=$1 AND t.user_id=$2""",
                EVENT, user_id,
            )
        return exists, row

    async def reconcile_crates(self, user_id):
        """Credit pre-upgrade earned rolls when the player opens their thread."""
        if now() < START:
            return 0
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                exists = await conn.fetchval(
                    'SELECT 1 FROM profile WHERE "user"=$1 FOR UPDATE', user_id
                )
                if not exists:
                    return 0
                row = await conn.fetchrow(
                    "SELECT * FROM eoo_newyear_threads WHERE event_year=$1 AND user_id=$2 FOR UPDATE",
                    EVENT, user_id,
                )
                if not row or row["paid_at"] or not row["progress"]:
                    return 0
                due = outstanding_rolls(row)
                if due:
                    await award_crates(conn, user_id, due)
                    await conn.execute("""
                        UPDATE eoo_newyear_threads SET crates_awarded=progress
                        WHERE event_year=$1 AND user_id=$2
                    """, EVENT, user_id)
                return len(due)

    async def advance(self, user_id, expected, choice):
        # Only the click's expected chapter may advance. Multiple open views,
        # repeated clicks, concurrent shards and stale interactions cannot skip.
        if expected not in (0, 1, 2):
            return "Open your current chapter first."
        if not chapter_open(expected, now()):
            return "This chapter is not currently open."
        winner = False
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                if expected == 2:
                    await conn.execute("SELECT pg_advisory_xact_lock($1)", FIRST_FINISH_LOCK)
                exists = await conn.fetchval(
                    'SELECT 1 FROM profile WHERE "user"=$1 FOR UPDATE', user_id
                )
                if not exists:
                    return "You need a character to weave a thread."
                await conn.execute(
                    "INSERT INTO eoo_newyear_threads (event_year,user_id,reward_rolls) VALUES ($1,$2,ARRAY[]::text[]) ON CONFLICT DO NOTHING",
                    EVENT, user_id,
                )
                row = await conn.fetchrow(
                    "SELECT * FROM eoo_newyear_threads WHERE event_year=$1 AND user_id=$2 FOR UPDATE",
                    EVENT, user_id,
                )
                if not chapter_open(expected, now()):
                    return "This chapter is no longer open."
                if row["progress"] != expected or row["paid_at"]:
                    return "That chapter has already been resolved. Your latest progress is shown below."
                step = row["quiz_step"]
                questions = QUIZZES[expected]
                if not isinstance(step, int) or not 0 <= step <= len(questions):
                    raise ValueError("Invalid stored trial quiz progress")
                if step < len(questions):
                    # Stage-specific button; repeat clicks cannot advance the next question.
                    try:
                        tag, submitted_step, answer = choice.split(":")
                        submitted_step, answer = int(submitted_step), int(answer)
                    except (ValueError, AttributeError):
                        return "Answer the Moira's knowledge challenge before completing her ritual."
                    if tag != "quiz" or submitted_step != step:
                        return "That question is no longer current. Your saved progress is shown below."
                    _, answers, correct, hint = questions[step]
                    if answer not in range(len(answers)):
                        return "Choose one of the offered answers."
                    if answer != correct:
                        return "Not quite. **Hint:** " + hint + " Try again; no reward is lost."
                    await conn.execute("""
                        UPDATE eoo_newyear_threads SET quiz_step=$3
                        WHERE event_year=$1 AND user_id=$2
                    """, EVENT, user_id, step + 1)
                    if step + 1 == len(questions):
                        return "Correct! Four knowledge questions complete. The final ritual awaits."
                    return f"Correct! Knowledge challenge **{step + 1}/{len(questions)}** complete."
                if choice.startswith("quiz:"):
                    return "Your knowledge challenge is already complete. Perform the final ritual below."
                if expected == 0:
                    if choice not in PAST:
                        return "Choose one of the three memories."
                    past, destiny = choice, None
                elif expected == 1:
                    if choice != "olive":
                        return "Hint: the sequence repeats every three symbols. Try again."
                    past, destiny = row["past_choice"], None
                else:
                    if choice not in DESTINIES:
                        return "Choose one of the three destinies."
                    past, destiny = row["past_choice"], choice
                earlier = outstanding_rolls(row)  # validate prior rolls and receipts
                rolled = roll_crate()
                rolls = list(row["reward_rolls"] or []) + [rolled]
                # Profile and event row are locked in the same order everywhere.
                # Award and durable completion/receipt commit or roll back together.
                await award_crates(conn, user_id, earlier + [rolled])
                completed_at = await conn.fetchval("""
                    UPDATE eoo_newyear_threads
                    SET progress=$3, past_choice=$4, destiny=$5, reward_rolls=$6,
                        crates_awarded=$3, quiz_step=0, earned_at=clock_timestamp()
                    WHERE event_year=$1 AND user_id=$2
                    RETURNING earned_at
                """, EVENT, user_id, expected + 1, past, destiny, rolls)
                if expected == 2:
                    first_id = await conn.fetchval("""
                        INSERT INTO eoo_newyear_winner(event_year,user_id,completed_at)
                        VALUES($1,$2,$3) ON CONFLICT(event_year) DO NOTHING RETURNING user_id
                    """, EVENT, user_id, completed_at)
                    winner = first_id == user_id
                await conn.execute("""
                    INSERT INTO eoo_newyear_announcements(event_year,user_id,chapter,completed_at,is_first)
                    VALUES($1,$2,$3,$4,$5) ON CONFLICT DO NOTHING
                """, EVENT, user_id, expected+1, completed_at, winner)
        # Deliver only after progress and inventory have committed. If Discord
        # fails, the outbox loop retries; never lose or re-roll the crate.
        task = asyncio.create_task(self.announce_after_commit(user_id, expected+1))
        self.announce_tasks.add(task)
        task.add_done_callback(self.announce_tasks.discard)
        return reward_notice(expected, rolled, len(earlier), winner)

    async def render(self, user_id, notice=None):
        exists, row = await self.read(user_id)
        when = now()
        if exists and row and not row["paid_at"] and row["progress"] > row["crates_awarded"] and when >= START:
            recovered = await self.reconcile_crates(user_id)
            if recovered:
                extra = f"{recovered} previously earned crate(s) added to your inventory."
                notice = f"{notice}\n{extra}" if notice else extra
            exists, row = await self.read(user_id)
        progress = row["progress"] if row else 0
        historical = bool(row and row["paid_at"] and row["reward_rolls"] is None)
        if historical:
            reward_text = f"{progress} Uncommon crate(s)" + (" • 1 Magic crate • Weaver of 2027 achievement" if progress == 3 else "")
            reward_text += " (previously distributed)"
        elif row:
            counts = reward_counts(row)
            reward_text = " • ".join(f"{count} {rarity.title()}" for count, rarity in zip(counts, RARITIES) if count) or "None earned yet"
            if progress == 3:
                if row["weapon_item_id"]:
                    reward_text += f" • **{WEAPON_NAME}** (Wand, 101 damage, one hand) • Item ID: {row['weapon_item_id']}"
                elif row["is_winner"]:
                    reward_text += " • First finisher: a very special weapon and token of the year spent (January 4)"
        else:
            reward_text = "None earned yet"
        embed = discord.Embed(title="The Unwritten Thread", color=0x9E7ABB)
        options = []
        art = "banner"
        if not exists:
            embed.description = "Create a character before meeting the Moirai."
        elif progress == 3:
            embed.description = (
                f"You leave behind {PAST.get(row['past_choice'], 'the past')} and embrace **{row['destiny'].title()}**.\n\n"
                + DESTINIES.get(row["destiny"], "Your new thread awaits.")
            )
            art = "complete"
        elif when < START:
            embed.description = "The Moirai arrive on December 30 at a surprise time. Watch the event announcements for the opening."
        elif when >= CLOSE:
            embed.description = "The threads of the new year have been sealed. Participation is closed."
        elif not chapter_open(progress, when):
            embed.description = f"Your next chapter, **{CHAPTERS[progress]}**, unlocks at a surprise time on {UNLOCK[progress].strftime('%B %d')} (UTC). Watch the event announcements."
        elif (step := row["quiz_step"] if row else 0) < len(QUIZZES[progress]):
            art = CHAPTERS[progress].lower()
            question, answers, correct, hint = QUIZZES[progress][step]
            embed.description = (
                f"**{ROMANS[progress]}. {CHAPTERS[progress]} — {TRIAL_TITLES[progress]}**\n"
                f"Knowledge challenge **{step + 1}/4** • Trial step {step + 1}/5\n\n"
                f"**{question}**"
            )
            options = quiz_options(user_id, progress, step)
        elif progress == 0:
            art = "atropos"
            embed.description = "**I. Atropos — The Severing**\nFinal ritual · Step 5/5\nWhat will you leave behind with the old year?"
            options = [(v.title(), k, discord.ButtonStyle.secondary) for k, v in PAST.items()]
        elif progress == 1:
            art = "clotho"
            embed.description = "**II. Clotho — The Weaving**\nFinal ritual · Step 5/5\nComplete the repeating pattern:\n\nSpindle · Moon · Olive\nSpindle · Moon · **?**"
            options = [(v.title(), v, discord.ButtonStyle.secondary) for v in ("olive", "sun", "laurel")]
        else:
            art = "lachesis"
            embed.description = "**III. Lachesis — The Destiny**\nFinal ritual · Step 5/5\nWhat will your new thread hold?"
            options = [(v.title(), v, discord.ButtonStyle.primary) for v in DESTINIES]
        if notice:
            embed.add_field(name="Message from the Moirai", value=notice, inline=False)
        embed.add_field(name="Your progress", value=f"{progress}/3 chapters", inline=True)
        embed.add_field(
            name="Earned rewards",
            value=reward_text,
            inline=False,
        )
        if progress == 0:
            status = "Not yet earned"
        elif historical or row["paid_at"]:
            status = "Distributed"
        else:
            status = f"{row['crates_awarded']}/{progress} earned crate(s) credited to your inventory."
            if progress == 3 and row["is_winner"]:
                status += " As the first finisher, your special weapon will be distributed from January 4 (UTC)."
        embed.add_field(name="Reward status", value=status, inline=False)
        embed.set_footer(text="Dec 30 – Jan 3 inclusive (UTC) • Finish any unlocked chapters before the cutoff")
        if exists:
            options.append(("Refresh", "refresh", discord.ButtonStyle.secondary))
        view = ThreadView(self, user_id, options, progress) if options else None
        return embed, view, attachment(embed, art)

    async def send_help(self, ctx):
        prefix = getattr(ctx, "clean_prefix", "$")
        play_commands = f"`{prefix}newyear`"
        embed = discord.Embed(
            title="The Unwritten Thread | Event Guide",
            description="The Moirai have cut the thread of 2026. A new one awaits. "
                        "Complete three mythological trials, five steps each, to shape your destiny for 2027.",
            color=0x9E7ABB,
        )
        embed.add_field(
            name="When can I play?",
            value="December 30, 2026 through January 3, 2027 inclusive (UTC). "
                  "Participation ends at 00:00 UTC on January 4.",
            inline=False,
        )
        embed.add_field(
            name="Three trials",
            value="Each trial contains **four knowledge questions** about Greek mythology and world traditions, followed by its final ritual. "
                  "Wrong answers give hints and can be retried.\n\n"
                  "**I. Atropos** — opens Dec 30. Face the past and choose what to leave behind.\n"
                  "**II. Clotho** — opens Dec 31. Weave your knowledge and complete a pattern.\n"
                  "**III. Lachesis** — opens Jan 1. Test your wisdom and choose your destiny.\n"
                  f"Each opens at a surprise time announced in <#{LIFECYCLE_CHANNEL}>.",
            inline=False,
        )
        embed.add_field(
            name="Missed a day? No problem.",
            value="Chapters unlock in order. Complete any unlocked chapters back-to-back, "
                  "including all three on January 2 or 3. No daily login requirement.",
            inline=False,
        )
        embed.add_field(
            name="Rewards",
            value="Each completed trial earns 1 random crate: **Divine, Fortune or Legendary**, "
                  "each equally likely and rolled independently. Your crate is added to your inventory immediately. "
                  "The **first hero to complete all three trials** also earns a very special weapon and token of the year spent, "
                  "distributed from January 4 (UTC). Your rolls are saved permanently; no separate claim is needed. "
                  "Even if you miss a trial, completed trials still earn their crates.",
            inline=False,
        )
        embed.add_field(
            name="How to play",
            value=f"Use {play_commands} with an existing character. "
                  "Select **Open my thread**. Your choices and crate rolls are private. "
                  f"Each completed trial is publicly announced in <#{ANNOUNCE_CHANNEL}>. "
                  "You can reopen the event to check saved progress and rewards.",
            inline=False,
        )
        embed.set_footer(text="No extra currency • no cooldown on unlocked chapters • same reward odds for all destinies")
        file = attachment(embed, "banner")
        kwargs = {"embed": embed}
        if file:
            kwargs["file"] = file
        await ctx.send(**kwargs)

    @commands.command(name="newyearhelp", brief="Read the New Year event guide")
    async def newyearhelp(self, ctx):
        """Show the public, spoiler-free guide to The Unwritten Thread."""
        await self.send_help(ctx)

    @commands.command(name="newyear", brief="Weave your New Year destiny")
    async def newyear(self, ctx, action: str = "play"):
        """Open your private thread, or use action help for the public guide."""
        if action.lower() == "help":
            return await self.send_help(ctx)
        if action.lower() != "play":
            return await ctx.send("Use action play or help.")
        embed = discord.Embed(
            title="The Unwritten Thread",
            description="The Moirai have cut the thread of 2026. A new one awaits.\n"
                        "Play three five-step mythology trials between December 30 and January 3 (UTC). "
                        "Open your private thread to begin or review your rewards.",
            color=0x9E7ABB,
        )
        file = attachment(embed, "banner")
        view = ThreadView(self, ctx.author.id, [("Open my thread", "refresh", discord.ButtonStyle.primary)],
                          None, launch=True)
        kwargs = dict(embed=embed, view=view)
        if file:
            kwargs["file"] = file
        await ctx.send(**kwargs)

    async def summary(self):
        async with self.bot.pool.acquire() as conn:
            return await conn.fetchrow("""
                WITH pending_rolls AS (
                    SELECT unnest(reward_rolls[crates_awarded+1:progress]) AS rarity FROM eoo_newyear_threads
                    WHERE event_year=$1 AND paid_at IS NULL
                )
                SELECT count(*) FILTER (WHERE progress>0) AS participants,
                       count(*) FILTER (WHERE progress=3) AS completed,
                       count(*) FILTER (WHERE progress>0 AND paid_at IS NULL AND (crates_awarded<progress OR user_id=(SELECT user_id FROM eoo_newyear_winner WHERE event_year=$1))) AS pending,
                       count(*) FILTER (WHERE paid_at IS NOT NULL OR (progress>0 AND crates_awarded=progress AND user_id IS DISTINCT FROM (SELECT user_id FROM eoo_newyear_winner WHERE event_year=$1))) AS distributed,
                       coalesce(sum(crates_awarded),0) AS crates_credited,
                       (SELECT count(*) FROM pending_rolls WHERE rarity='divine') AS divine,
                       (SELECT count(*) FROM pending_rolls WHERE rarity='fortune') AS fortune,
                       (SELECT count(*) FROM pending_rolls WHERE rarity='legendary') AS legendary,
                       count(*) FILTER (WHERE user_id=(SELECT user_id FROM eoo_newyear_winner WHERE event_year=$1) AND paid_at IS NULL) AS wands,
                       (SELECT user_id FROM eoo_newyear_winner WHERE event_year=$1) AS winner,
                       (SELECT count(*) FROM eoo_newyear_announcements WHERE event_year=$1 AND sent_at IS NULL) AS announcements_pending
                FROM eoo_newyear_threads WHERE event_year=$1
            """, EVENT)

    async def pay_one(self, ctx, user_id):
        if now() < CLOSE:
            return "closed"
        # create_item uses this existing schema helper. Run outside the payout
        # transaction to avoid acquiring an extra connection while holding locks.
        await self.bot._ensure_allitems_element_column()
        async with self.bot.pool.acquire() as conn:
            async with conn.transaction():
                exists = await conn.fetchval(
                    'SELECT 1 FROM profile WHERE "user"=$1 FOR UPDATE', user_id
                )
                row = await conn.fetchrow("""
                    SELECT * FROM eoo_newyear_threads WHERE event_year=$1 AND user_id=$2 FOR UPDATE
                """, EVENT, user_id)
                if not row or row["paid_at"] or not row["progress"]:
                    return "already"
                if now() < CLOSE:
                    return "closed"
                due = outstanding_rolls(row)
                first_id = await conn.fetchval("SELECT user_id FROM eoo_newyear_winner WHERE event_year=$1", EVENT)
                eligible = row["progress"] == 3 and first_id == user_id
                if not due and not eligible:
                    return "already"
                if not exists:
                    return "missing"
                # Recover only legacy unpaid rolls. Immediately awarded crates are never paid twice.
                await award_crates(conn, user_id, due)
                weapon_id = None
                if eligible:
                    item = await self.bot.create_item(
                        name=WEAPON_NAME, value=0, type_=WEAPON_TYPE.value,
                        damage=WEAPON_DAMAGE, armor=0, owner=user_id,
                        hand=WEAPON_TYPE.get_hand().value, element="Light",
                        equipped=False, conn=conn,
                    )
                    weapon_id = item["id"]
                # Durable event audit and award share the exact same transaction.
                await conn.execute("""
                    UPDATE eoo_newyear_threads
                    SET paid_at=now(), paid_by=$3, weapon_item_id=$4, crates_awarded=progress
                    WHERE event_year=$1 AND user_id=$2
                """, EVENT, user_id, ctx.author.id, weapon_id)
        return "paid"

    @commands.command(name="newyeargm", brief="Review or distribute New Year rewards")
    @is_gm()
    async def newyeargm(self, ctx, action: str = "status"):
        action = action.lower()
        if action not in ("status", "pay"):
            return await ctx.send("Use action status or pay.")
        if action == "pay":
            if now() < CLOSE:
                return await ctx.send(f"Distribution opens {discord_time(CLOSE)}.")
            async with self.bot.pool.acquire() as conn:
                rows = await conn.fetch("""
                    SELECT user_id FROM eoo_newyear_threads
                    WHERE event_year=$1 AND progress>0 AND paid_at IS NULL
                    AND (crates_awarded<progress OR user_id=(SELECT user_id FROM eoo_newyear_winner WHERE event_year=$1)) ORDER BY user_id
                """, EVENT)
            results = {"paid": 0, "missing": 0, "already": 0, "error": 0, "closed": 0}
            for row in rows:
                try:
                    result = await self.pay_one(ctx, row["user_id"])
                    results[result] += 1
                except Exception:
                    log.exception("Could not distribute New Year reward to %s", row["user_id"])
                    results["error"] += 1
            prefix = (
                f"Distributed this run: **{results['paid']}**. Missing profiles: {results['missing']}; "
                f"errors: {results['error']}; already distributed: {results['already']}. "
                "Failed/missing rows remain pending; rerun safely.\n\n"
            )
        else:
            prefix = ""
        stats = await self.summary()
        first = f"<@{stats['winner']}>" if stats["winner"] else "Not yet established"
        await ctx.send(
            prefix
            + f"**The Unwritten Thread — GM status**\n"
              f"Participants: {stats['participants']} • Completed: {stats['completed']}\n"
              f"Distributed: {stats['distributed']} • Pending: {stats['pending']}\n"
              f"Crates already credited: {stats['crates_credited']}.\n"
              f"Pending legacy crates: {stats['divine']} Divine / {stats['fortune']} Fortune / {stats['legendary']} Legendary.\n"
              f"First finisher: {first} • Pending special weapon: {stats['wands']}.\n"
              f"Pending trial announcements: {stats['announcements_pending']}.\n"
              f"Trial crates are awarded automatically. The single winner's weapon distribution opens {discord_time(CLOSE)}. "
              "Use action pay to distribute the winner's weapon and any outstanding legacy crates.",
            allowed_mentions=discord.AllowedMentions.none(),
        )


async def setup(bot):
    await bot.add_cog(NewYear(bot))
