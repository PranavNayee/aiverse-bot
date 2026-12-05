"""Builds plan/master_calendar.json (60 days: 2026-12-07 -> 2027-02-04).
Run:  python kids-bot/plan/build_calendar.py
Every theme is checked against the bot's own safety_check.BANNED_TERMS before writing."""
import datetime as dt, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
START, DAYS = dt.date(2026, 12, 7), 60

# (title_hint, theme, learning_goal, keywords)
W = {
 0: ("routines", [  # Monday
  ("Stretch Like a Bunny", "waking up and stretching arms and toes like a sleepy bunny", "calm morning stretching routine", ["morning","stretch","wake up"]),
  ("Splashy Hand Wash", "washing hands with soap bubbles before snack time", "washing hands for a count of ten", ["hands","soap","wash"]),
  ("Pajama Parade", "putting on cosy pajamas and fluffy slippers", "getting dressed for bed by myself", ["pajamas","slippers","bedtime"]),
  ("Breakfast Spoon Song", "eating breakfast with a spoon and trying one new food", "trying new foods and using a spoon", ["breakfast","spoon","food"]),
  ("Shoes On Hop Hop", "putting on shoes and getting ready to go outside", "dressing for outdoor play", ["shoes","outside","ready"]),
  ("Warm Woolly Morning", "wearing a sweater, hat and mittens on a chilly morning", "dressing warmly in winter", ["winter","sweater","mittens"]),
  ("Sip Sip Water Song", "drinking a little water through the day", "drinking water happily", ["water","drink","healthy"]),
  ("Pack My Little Bag", "packing a small bag for playschool", "getting ready for school with a checklist", ["bag","school","pack"]),
  ("Hello and Goodbye Wave", "saying hello and goodbye with a friendly wave", "greetings and goodbyes", ["hello","goodbye","wave"]),
 ]),
 1: ("numbers", [  # Tuesday
  ("Three Little Ducklings", "counting one to three little ducklings by the pond", "counting 1 to 3", ["counting","three","ducks"]),
  ("Four Fluffy Clouds", "counting one to four fluffy clouds drifting by", "counting 1 to 4", ["counting","four","clouds"]),
  ("Five Garden Hops", "counting one to five gentle hops and claps", "counting 1 to 5 with movement", ["counting","five","hops"]),
  ("Six Sunny Sunflowers", "counting one to six tall sunflowers", "counting 1 to 6", ["counting","six","flowers"]),
  ("Seven Rolling Wheels", "counting one to seven wooden toy wheels rolling", "counting 1 to 7", ["counting","seven","wheels"]),
  ("Eight Bouncy Balls", "counting one to eight soft bouncy balls", "counting 1 to 8", ["counting","eight","balls"]),
  ("Nine Tiny Pebbles", "counting one to nine smooth pebbles by the stream", "counting 1 to 9", ["counting","nine","pebbles"]),
  ("Marching Steps and Flag Colours", "counting ten happy steps and waving a flag on Republic Day", "counting 1 to 10 and a festival day", ["republic day","counting","flag","steps"]),
  ("Ten Little Lights Count Down", "counting down from ten to one as little lights go to sleep", "counting backwards 10 to 1", ["countdown","ten","numbers"]),
 ]),
 2: ("abc", [  # Wednesday
  ("A B C Apple Basket", "singing the sounds of A, B and C with an apple, a bear and a cat", "letter sounds A B C", ["abc","phonics","a b c"]),
  ("D E F Friends", "playing with the sounds of D, E and F", "letter sounds D E F", ["abc","phonics","d e f"]),
  ("G H I Garden", "finding G, H and I sounds in the garden", "letter sounds G H I", ["abc","phonics","g h i"]),
  ("J K L Jumping Song", "jumping to the sounds of J, K and L", "letter sounds J K L", ["abc","phonics","j k l"]),
  ("M N O Moon Song", "humming the sounds of M, N and O", "letter sounds M N O", ["abc","phonics","m n o"]),
  ("P Q R Picnic", "sharing a picnic with P, Q and R sounds", "letter sounds P Q R", ["abc","phonics","p q r"]),
  ("S T U Sunny Day", "singing S, T and U sounds on a sunny day", "letter sounds S T U", ["abc","phonics","s t u"]),
  ("Five Happy Vowels", "making funny faces with A, E, I, O and U", "hearing the five vowels", ["vowels","abc","sounds"]),
  ("V to Z Finish Line", "skipping through V, W, X, Y and Z sounds", "letter sounds V to Z", ["abc","phonics","v w x y z"]),
 ]),
 3: ("colours", [  # Thursday
  ("Red Red Strawberry", "spotting red strawberries, apples and ladybirds", "recognising red", ["colours","red","fruit"]),
  ("Blue Sky and Blue Sea", "finding blue skies, blue waves and blue bubbles", "recognising blue", ["colours","blue","sky"]),
  ("Sunshine Yellow", "finding yellow bananas, ducklings and sunflowers", "recognising yellow", ["colours","yellow","sun"]),
  ("Green Leaf Walk", "walking through green grass, leaves and frogs", "recognising green", ["colours","green","leaf"]),
  ("Round Round Circles", "finding circles in wheels, plates and the moon", "recognising circles", ["shapes","circle","round"]),
  ("Kites in the Sky", "flying paper kites in bright colours on Makar Sankranti", "colour names and a kite festival", ["kite","uttarayan","sankranti","colours"]),
  ("Square and Triangle Town", "building a little town from squares and triangles", "recognising squares and triangles", ["shapes","square","triangle"]),
  ("Rainbow After Rain", "naming the colours of a rainbow after a gentle shower", "rainbow colour order", ["rainbow","colours","rain"]),
  ("Orange and Purple Picnic", "matching orange carrots and purple grapes", "recognising orange and purple", ["colours","orange","purple"]),
 ]),
 4: ("animals", [  # Friday
  ("Sleepy Farm Friends", "saying goodnight to gentle farm animals", "farm animal names and sounds", ["animals","farm","sounds"]),
  ("Puddle Duckling Walk", "watching ducklings waddle and splash in puddles", "water animals", ["animals","duck","pond"]),
  ("Bunny Hop Hop", "hopping gently like a bunny through clover", "hopping and animal names", ["animals","bunny","hop"]),
  ("Slow Slow Turtle", "walking slowly like a friendly turtle", "slow and fast", ["animals","turtle","slow"]),
  ("Little Birds Wake Up", "listening to little birds chirp at sunrise", "bird sounds", ["animals","bird","morning"]),
  ("Butterfly Garden", "watching butterflies flutter between flowers", "insects and flowers", ["animals","butterfly","flowers"]),
 ]),
 5: ("manners", [  # Saturday
  ("Breathe Like a Balloon", "naming happy and calm feelings and taking slow belly breaths", "feelings and calm breathing", ["feelings","calm","breathe"]),
  ("Pass the Wooden Train", "sharing toys and taking turns with friends", "sharing and turns", ["sharing","turns","friends"]),
  ("Two Magic Kind Words", "saying please and thank you at snack time", "polite words", ["manners","please","thank you"]),
  ("Try Again Little Sprout", "trying something new gently even when you wobble", "patience and confidence", ["try again","brave","kind"]),
  ("Kind Hands Song", "using kind hands to pat, help and hug", "gentle kind hands", ["kind","hands","gentle"]),
  ("Saying Sorry Softly", "saying sorry softly and making friends again", "apologising kindly", ["sorry","friends","kind"]),
  ("Little Helpers at Home", "helping at home by setting spoons and folding socks", "helping family", ["helping","home","family"]),
  ("Waiting for My Turn", "waiting quietly for a turn on the slide", "patience and turns", ["waiting","turn","patient"]),
 ]),
 6: ("bedtime", [  # Sunday
  ("Sleepy Little Cloud", "getting cosy for bedtime under a gentle moon", "calm bedtime wind-down", ["sleep","moon","bedtime"]),
  ("Longest Night Stars", "watching soft stars on the longest night of winter", "gentle night time calm", ["winter","stars","night"]),
  ("Goodnight Garden Friends", "saying goodnight to every garden friend", "goodnight routine", ["goodnight","garden","sleep"]),
  ("Cosy Blanket Song", "snuggling under a soft blanket on a cold night", "winter bedtime comfort", ["blanket","winter","cosy"]),
  ("Quiet Rain Lullaby", "listening to quiet rain from a warm bed", "relaxing with gentle sounds", ["rain","lullaby","sleep"]),
  ("Dreamy Little Boat", "rocking in a dreamy boat across a calm moon lake", "slow breathing and calm", ["dream","boat","lullaby"]),
  ("Teddy Says Goodnight", "tucking teddy in and saying goodnight", "bedtime with a soft toy", ["teddy","goodnight","sleep"]),
  ("Sleepy Sunrise Wait", "dreaming until the sunrise says good morning", "sleep until morning", ["sunrise","dream","sleep"]),
 ]),
}

# Seasonal overrides (date -> weekday-slot replacement). Dates for Indian festivals can shift by a day: check before posting.
SEASON = {
 "2026-12-25": ("manners","Gifts of Kindness","giving a small handmade gift and a warm hug to a friend in winter","kindness and giving",["winter","kindness","gift","holiday"],"hinglish"),
 "2027-01-01": ("emotions","New Year Little Wishes","making one gentle wish for the new year and trying one new thing","new beginnings and trying",["new year","wish","try new"],"english"),
 "2027-01-13": ("routines","Warm Lohri Evening","gathering with family on a cosy winter evening","winter family time",["lohri","winter","family"],"hinglish"),
}
HINGLISH_WEEKDAYS = {0, 6}   # Mondays and Sundays; festival days forced to hinglish
FORCE_HINGLISH = {"2027-01-14", "2027-01-26"}
PALETTES = ["sunny_meadow","peach_morning","mint_lagoon","lavender_cloud","buttercup_park"]
MELODIES = ["bounce_c","skip_f","bell_g","waltz_c","marimba_d"]
CALM_MELODIES = ["waltz_c","bell_g"]
CASTS = [["pip_bunny","milo_bear"],["milo_bear","tara_bird","pip_bunny"],["tara_bird","pip_bunny"],["pip_bunny","milo_bear","tara_bird"]]
PHASES = [(1,14,"Foundation: build a library and teach the algorithm what the channel is"),
          (15,35,"Consistency: daily rhythm; double down on the best weekday series"),
          (36,60,"Compounding: repeat winners with fresh themes; push watch-time per viewer")]
PURPOSE = {0:"routine habit / parent-search topic",1:"high replay value (counting)",2:"parent-search topic (phonics)",
           3:"visual + replayable (colours)",4:"broad appeal (animals)",5:"weekend long special (150s)",6:"calm / sleep playlist watch-time"}

def phase(n):
    return next(p[2] for p in PHASES if p[0] <= n <= p[1])

def build():
    idx = {k: 0 for k in W}; out = []
    for i in range(DAYS):
        d = START + dt.timedelta(days=i); wd = d.weekday(); ds = d.isoformat()
        cat, items = W[wd]
        if ds in SEASON:
            cat2, ti, th, goal, kw, lang = SEASON[ds]; item = (ti, th, goal, kw); cat = cat2
            if wd == 4: idx[4] += 0  # seasonal replaces an animals slot; list has spare entries
        else:
            item = items[idx[wd] % len(items)]; idx[wd] += 1
            lang = "hinglish" if (wd in HINGLISH_WEEKDAYS or ds in FORCE_HINGLISH) else "english"
        ti, th, goal, kw = item
        calm = wd == 6
        out.append({
          "day": i + 1, "date": ds, "weekday": d.strftime("%A"),
          "post_time": "10:00" if wd in (5, 6) else "18:00", "timezone": "Asia/Kolkata",
          "language": lang, "target_seconds": 150 if wd in (5, 6) else 90,
          "topic": {"id": f"cal_{i+1:02d}_{re.sub(r'[^a-z0-9]+','_',ti.lower()).strip('_')[:28]}",
                    "category": cat, "title_hint": ti, "theme": th, "learning_goal": goal, "keywords": kw},
          "palette": PALETTES[i % 5],
          "melody_mode": (CALM_MELODIES if calm else MELODIES)[i % (2 if calm else 5)],
          "cast": CASTS[i % 4],
          "series": f"{d.strftime('%A')} {cat.title()}",
          "phase": phase(i + 1), "purpose": PURPOSE[wd],
          "festival_check": ds in SEASON or ds in FORCE_HINGLISH,
        })
    return out

CHECKPOINTS = [
 {"day":7,"date":"2026-12-13","do":["Look at impressions CTR and average % viewed per video in YouTube Studio","Fix any thumbnail with CTR below ~4%","Confirm Made for Kids is set on every upload"]},
 {"day":14,"date":"2026-12-20","do":["Rank the 7 weekday series by average view duration","Plan to repeat the top 2 series with fresh themes","Check no video was flagged as repetitive or limited ads"]},
 {"day":30,"date":"2027-01-05","do":["Compare weekday 18:00 vs weekend 10:00 slots and move the weaker slot","Note subscribers and public watch hours vs thresholds","Drop the weakest category from the rotation"]},
 {"day":55,"date":"2027-01-30","do":["Accept the updated YPP terms in YouTube Studio (deadline 31 Jan 2027)","Record subscribers and watch hours before the 1 Feb threshold change"]},
 {"day":60,"date":"2027-02-04","do":["Review all 60 videos; keep winners, rebuild losers","Generate the next 60-day calendar from what worked"]},
]

def main():
    from safety_check import BANNED_TERMS
    days = build(); bad = []
    for e in days:
        t = e["topic"]
        blob = " ".join([t["title_hint"], t["theme"], t["learning_goal"], *t["keywords"]])
        m = BANNED_TERMS.search(blob)
        if m: bad.append((e["date"], m.group(0)))
    assert not bad, f"Safety filter would reject: {bad}"
    assert len({e["topic"]["id"] for e in days}) == DAYS
    cal = {
      "calendar_version": 1, "channel": "Sunny Sprouts", "generated": "2026-12-04",
      "start": days[0]["date"], "end": days[-1]["date"], "videos": DAYS,
      "rules": {"max_videos_per_day": 1, "review_mode": "approve (first 20 uploads)", "made_for_kids": True,
                "language_override": "CLI --language beats the calendar value"},
      "monetization_targets": {
        "note": "Calendar cannot guarantee monetisation. Targets are YouTube's published rules.",
        "before_2027_02_01": "1,000 subs + 4,000 public watch hours (12 months) [or 10M Shorts views/90d]",
        "from_2027_02_01": "1,000 subs + 8,000 public watch hours (365 days) [or 20M Shorts views/90d]",
        "early_tier": "500 subs gives fan-funding features only, not ad revenue",
        "action": "Accept updated YPP terms in Studio by 2027-01-31"},
      "checkpoints": CHECKPOINTS, "days": days}
    p = os.path.join(HERE, "master_calendar.json")
    json.dump(cal, open(p, "w"), indent=2, ensure_ascii=False); print("wrote", p, len(days), "days")

if __name__ == "__main__":
    main()
