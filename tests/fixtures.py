"""Synthetische Daten im Format des MoneyMoney-Exports (Property-List-Dicts).

Nachgebaut ist die Kontenstruktur: privater Bereich mit Liquiditaet, Anlagen,
Beteiligungen, Verbindlichkeiten; dazu eine GbR mit Kontokorrent, Immobilie,
Verkaeuferdarlehen (manuell) und Kapitalkonten. Namen und Betraege sind frei erfunden.
"""
from __future__ import annotations

import itertools
import os
import random
import re
import signal
import sys
import threading
import time
import traceback
import uuid as _uuid
from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from typing import Dict, Iterable, Iterator, List

U: Dict[str, str] = {}

# random cases a night found (KONTOR_FUZZ_RANDOM) -- once fixed, their number goes here, so every run checks them from then on
FOUND: List[int] = [377654401, 357881360,     # 3.16.58: two payments of one amount, one took the other's only counterpart
                     763175317,                   # 3.16.62: a moved mirrored booking, its original entered again -- mirrored twice
                     224088165,                   # 3.16.100: two PayPal transfers of one amount a week apart (the worlds no longer build that)
                     754384078,                   # 3.17.16: many of one amount -- a payment to another area took a booking by hand a payment without IBAN could as well belong to
                     725914894,                   # 3.17.25: an insurance of one amount let a top-up take a contribution's booking on the participation
                     456949213, 895483918,        # 3.17.25: an extra loan payment dated before interest booked at the month's end (the worlds no longer build that)
                     225758066,                   # 3.17.25: a mirrored booking moved beyond MIRROR_MOVED_DAYS, its original entered again: a note, by design
                     849776721, 474654560,        # 3.17.78: a value adjustment made later for an earlier month end let an exact stake stay a cent off (pre-3.16.99 rule)
                     344278157, 100839800,        # 3.17.79: a friend's payment without IBAN, nearer, took the booking of a payment to another area -- its own booking names him
                     212434630,                   # 3.17.79: two friend's loans of one amount days apart, each booked days later (the worlds no longer build that)
                     471124249, 714988361,        # 3.17.89: a transfer to another area on the day a friend's loan was booked by hand took that booking (cash flow; the name says whose it is)
                     872318875,                   # 3.17.89: a booking entered before Kontor's adjustment but dated after it let a stake stay a cent off (pre-3.16.99 rule)
                     661889513, 112368935,        # 3.17.156 (data worlds): the long word sought in a world without categories, the odd booking's text in a bare one -- neither has it
                     179703556,                   # 3.17.163: a moved mirrored booking beyond MIRROR_MOVED_DAYS, a booking of yours of that amount next to it: taken for its original, a note
                     56056292, 87385103, 532375130,   # 3.17.163 (data worlds): many bookings without a category and a long list of category names -- the result was cut
                     500484096,                   # 3.18.42 (data worlds): a booking by hand into a category of MoneyMoney with a path of 390 letters -- refused as too long
                     207804911,                   # 3.18.48 (data worlds): a combination of accounts in two positions -- its parts not in the order of the balance sheet
                     812016272,                   # 3.18.48 (data worlds): the odd booking sought on the iPhone -- a row clicked before the search was taken
                     627727206,                   # night of 3.18.97 (rule worlds): a loan's annuity of 1500 to an account of another area took a payment's place -- the walk's own amount
                     15496745,                    # night of 3.18.97 (rule worlds): a booking by hand before "Buchen ab" held its waiting counterpart back no longer -- mirrored, then twice
                     399974651,                   # night of 3.18.97 (data worlds): a category with " / " in its name booked by hand -- written as MoneyMoney writes it, the walk expected Kontor's
                     636136516,                   # night of 3.18.97 (suggestions): the home town in 12 of 52 counterparties counted as rare -- a reason
                     677861055, 743276562,        # night of 3.18.97 (suggestions): four sure ones wrong, each a booking the world put aside by chance
                     689917160,                   # night of 3.18.146 (property calculation): the LTV from the debt before its rounding to the cent -- a ten-thousandth off the one shown
                     615027881,                   # night of 3.18.146 (property calculation): an IRR of −99.98 % -- the test's own check reached −100 %
                     104664012, 214763346,        # night of 3.18.146 (property calculation): the same two, another world each
                     561853769,                   # night of 3.18.146 (suggestions): a city, then "Kauf" of the card payments' text taken as the reason
                     630483385,                   # night of 3.18.146 (rule worlds): a small credit without an account taken as the transfer's counterpart
                     1189, 1211, 1417, 1440,      # account mirror worlds (transfer truth): a booking of the next month's transfer, a far named
                     1457, 1888, 7046,            # leg before a same-day bare one, lost money, a booking made while another's credit was on its way
                     273, 4624,                   # ... payment without IBAN: a waiting one booked on its own day; lost money ruled out by a credit days before
                     101, 281,                    # ... cautiously: what waited left as older; days that cannot all be booked without a word
                     48387054, 109167954,         # night of 3.18.178 (transfer truth): what waited only for a booking of the same run left to the next
                     20401171,                    # ... payment without IBAN: the same
                     226209378, 834765290,        # ... a stranger's credit taken as certain while a credit naming another account of the payer waited for its payment
                     820784452, 630064323,        # ... cautiously: a day you chose, mirrored, said to no longer fit (no world tried kept it)
       29778002, 706577175, 917800502, 945601656, 350396990, 504986684,   # night of 3.18.180: the same as 48387054
       431646130,                   # ... a day booked in the run before (the order fixed it) said to no longer fit
       879028555, 526931408, 771236320,   # nights of 3.18.231 and 3.18.261 (account mirrors): a stranger's payment of the amount without IBAN taken for the one naming the other account
       307026456,                   # night of 3.18.261 (categorising): a counterparty's slip in another category voted for that one
       437250288,                   # night of 3.18.278 (property calculation): a follow-up repayment of 0 % on 4.88 € -- the instalment rounded up repaid it at 9 %, not at 8 %
       120265747,                   # night of 3.18.278 (rule worlds): a volatile company's stranger credited a payment's amount (0.07) -- the worlds no longer build that
       826843128, 899639561,        # night of 3.18.298 (depreciation): a refund beyond what was left of the building -- its book value below 0
       756581149,                   # ... a refund before its costs was lost, more written off than was paid
       964166461, 434312713, 651358927,        # review of the payment reminder: rent paid into an account known only from days before it was due -- nothing said so
       117376866,                   # night of 3.18.298 (a property like a depot): what the sale cost taken for paid into the property -- a value adjustment of that amount
       325538112,                   # night of 3.18.298 (suggestions): the only bookings of a counterparty with a category were ones the world put aside by chance
       629202913,                   # night of 3.18.299 (rule worlds): earlier month ends booked, a later one's cent of old waited only in the next run
       479077332,        # night of 3.18.310 (planning): an account called "Tagesgeld / Zinsen" taken for the interest of "Tagesgeld": its rule stayed behind (plan_names.OWN_ROWS)
       13495586, 529645357, 713054698,   # night of 3.18.299 (depreciation): declining, then 1 % a year -- longer than the 110 years the test asked for
       96373390, 163863656, 240073178,   # night of 3.18.310 (planning): an account called for a while as another one took that one's growth with it
       161115068, 407165414,        # ... one called for a while as another one's row ("Giro / Tilgung"): not said which was meant, by design
       424240522,        # ... another account now called "Beteiligung an Muster GbR": its bookings read otherwise, by design
       593357220, 48780093, 355774929]   # night of 3.18.310 (planning): a loan called after the other area -- its name ties it to the payments there, the figures booked are others
FOUND += [64661122, 45287194, 326110611,          # ... (accounts renamed): another one called like an account got its growth
          558365438, 90425164,                    # ... an account called "Depot / Zinsen" for a while lost what was planned for it
          69189423]                               # ... a loan named after the company (as above)
FOUND += [608757236, 314860720, 385884139]        # night of 3.18.398 (running month): interest and repayment of your own going opposite ways -- what is owed ends the repayment, the test knew no such end
FOUND += [11334339,                    # ... (state of safety): a right password took a failed try from the middle -- after a new start the warning was shorter
          173816724, 200869374,          # ... (payments that stand out): two alike with another of that amount between them; a regular income taken for one paid back
          122581876,                    # ... (input tax): an invoice rounded up by 40 cents, paid less its discount -- more tax than it states
          415794281, 832758014,         # ... all that was paid for an invoice and credit notes given back at once: not all of the tax with it
          130752097,                    # ... (reminders): two letters asked for the same sum -- the interest of the one month answered the other's
          264173829, 239184857,         # ... (rents, any text): a standing order's second payment 14 days after the first; a month named taken for the other property's
          233748514,                    # ... a debit returned in the bank's name, two it could be: the fee is the round one
          100123888, 257315034,         # ... (rents, mixed): a lease that begins the window lost its first rent; "Juli" of two years taken for a fixed text
          313313140, 320144809,         # ... one payer of two leases: the return and the tab Mieter took a payment for different ones
          637481926, 376667193, 463274582, 552201021,     # ... (area report): both charts below their tables -- a third page
          458617692,                    # ... (planning): a loan called after your company pairs otherwise -- money in transit is no account, by design
          77175596, 799946220, 665265210,        # ... (a property like a depot): the VAT in what its register holds is in no rent and no cost, the test took it for one
          84131702, 30592313, 937819633,          # ... (rents paid on time): "Miete August" in June and in July, the first two known -- the second taken for August's
          36695381, 30710590, 910660272,          # ... the first payment known is for the next month: the month before it was paid before anything was known
          38188541, 138587713, 477777657,         # ... one payer of several leases: December's rent of the one taken for the first of the other, from February on
          424232025, 319899851, 251542947,        # ... (company values): accounts that hold something without a single booking -- the test's second calculation knew no beginning for them
          61, 124, 190, 230, 251]                 # (the return's form, new in 3.18.427): 4 points between a number and its row's words, the limit 4 as well; a short last page

FOUND += [880557564, 87941594]                       # night of 3.18.430 (input tax): one cent paid once more -- a rounding, by design; the test wanted it said
FOUND += [169729938, 525632716, 378409921]           # (rule worlds): a world of 2027 whose accounts were fetched last in November 2026 -- the months since do not count, by design; the world now fetches on its day
FOUND += [931963171]                                 # night of 3.18.430 (distributions): an extra as high as the rate, 6 days before its day -- the rate by design, the test measured from the day booked after the weekend
FOUND += [978352364, 631082016, 628551365]           # (company values): the bank account overdrawn at the balance sheet's day -- a partner's loan counted twice again
FOUND += [16251122, 26921793, 6877106, 69578776, 225758066, 226209378, 832758014]          # (rent paid on time): a rent as high as two others' together, of one payer; "Miete April" on 1 and 29 March
FOUND += [300530624]                                 # night of 3.18.437 (input tax): three invoices paid as they ask, a cent less by another sum of theirs
FOUND += [331689722]                                 # night of 3.18.430 (never reminded): no rent for 17 months, both accounts named -- by design, the test knew of one
FOUND += [832761785, 233081910, 434928795, 589849996, 947768726]           # nights of 3.18.441 (leases): December's rent of one lease taken for the first of another two months on; a raise of 1 % on 5 cents of rent, entered for ever
FOUND += [14083251]                                  # night of 3.18.453 (input tax): an exchange -- the difference transferred holds another invoice's whole tax, by design; the test bound each payment alone
FOUND += [604730385]                                 # night of 3.18.453 (paid for you, any name): rent a partner took in, as high as the loan's instalment of that day -- taken for a transfer between the two
FOUND += [702606963]                                 # night of 3.18.443 (transfers of known truth): money that never came, a credit of the amount on the payee's other account -- counts as its money, by design; the test's world allowed it
FOUND += [709201675]                                 # night of 3.18.445 (input tax, mixed): two payments of one day for two leases, one naming its month -- the tab took them by number, the return the named one first
FOUND += [843340355, 152366827, 649126997]                                 # night of 3.18.446 (paid rents never reminded): a tenant called Jan taken for January
FOUND += [318314048, 317970167]                      # night of 3.18.465 (input tax, mixed): two leases of one payer, one due later in the month or the next -- what was paid ahead went to the other's month to come, the tab says this month's
FOUND += [998570428, 466664216]                      # ... (a property's life): sold under the category it was bought in, its calculation's price many times what was paid -- its sale taken for a refund
FOUND += [386043466]                                 # ... (worlds of data): a position chosen for a group did not count in the account of an asset, chosen for each category it did
FOUND += [151918524]                                 # ... (transfers of known truth): a stake booked on its own day, a transfer's as well -- the next one's day taken for certain, two were possible
FOUND += [914508238]                                 # ... (entered by hand): a price by hand that a rate, a notary, taxes and building work happened to add up to -- left out without a word
FOUND += [534611156]                                 # ... (refunds, overlapping): a withdrawal and a cost paid back of one amount in the same days, crossed
FOUND += [965679244]                                 # ... (worth of any size): the price of one property taken for the worth of another, as high, entered three days before
FOUND += [372607194, 287885839]                      # night of 3.18.475 (plans): a bank account called "Kapitalkonto", a capital account called "Kontokorrent" -- the first read as a partner's
FOUND += [332933420, 370116204]                      # ... (rents and their VAT): a rent due over a month after its month, left out; a debit returned, with the fee just another tenant's rent
FOUND += [261044512]                                 # ... (worlds of rules): a repayment moved to another day after the value adjustment -- half a cent of the share stayed as if nothing had changed
FOUND += [504714447]                                 # ... (input tax of electronic invoices): all paid so far is one invoice less its discount and another, to the cent -- its tax with this payment
FOUND += [102118799, 30330691, 964040875]            # ... (account mirror by trial): a mirrored day with two reasons -- both sets of worlds are held against it
FOUND += [644199731]                                 # ... (proposals of categories): Amazon, four purchases with a category, all of one, the others drawn from others
FOUND += [521651064]                                 # ... (two properties, one VAT return): a refund without a category, on the day and of the amount of a repair the partner paid
FOUND += [399165220, 55427312]                       # night of 3.18.477 (stakes of one amount, a payment without IBAN): one booked on its own day while its money was still to come
FOUND += [13364268]                                   # night of 3.18.477 (paid by somebody else, any name): the notary's bill of one investment as high as the costs added to another's worth
FOUND_ACCOUNTING: List[int] = [962194394,              # night of 3.18.481 (open items): a reminder's fee just as high as the next balance is more: taken for the amount
                               311730129, 42850760,   # night of 3.18.477 (balance sheet from the list): 0640 without its nought, 6400 of just its amount
                               71316700, 962024232, 490122429, 464266473,   # night of 3.18.475: a page of a PDF without a credit balance; January, the year's columns alone filled and no balance
                               923107329,             # night of 3.18.465 (columns): "Saldo Sep 2026" beside debit and credit in a file called October -- all asked, but shown as September's
                               206367464, 286358337, 467378938, 629881974,  # tests/test_accounting.py -- night of 3.18.398: credits written negative, a last page with one of them
                               460591140,             # ... debit and credit under one heading, the credits empty, beside a balance of the month before
                               29858025,              # ... a short list with several figures misread: its lines no longer held against each other
                               405844105, 12622, 1341,          # (statements with sides, new in 3.18.408): one side empty throughout, both headings in one cell of the PDF -- credits read as debits
                               9280874, 2912,         # (open items, new in 3.18.414): mostly credits -- asked, by design; the test knew no such answer
                               352023825,             # ... a day run into the amount beside it: the balance so far was taken for what is open
                               477773133,             # (statements with sides): every heading in the cell above the names, the debits empty -- credits read as debits
                               296874223,             # (trial balances): a last page of credits, its opening balances all 0 -- a figure misread turned a balance's side
                               394222274,             # (other programs): booked, and a balance of nought left empty -- asked, by design
                               219975762, 391836364,  # night of 3.18.430: a statement with sides, a list's second page -- fixed by 3.18.436 and 3.18.437
                               779418833, 969775473,  # night of 3.18.441 (trial balances): a last page whose sums alone fill a column; one without a minus after pages with some
                               240948771,             # ... so many balances on the other side than their names' that it asks what a minus is -- by design, the test did not know
                               767312536,             # ... its debits and credits apart there, no day due: a credit read as a debit
                               308381982,             # ... a last page of one line: the same
                               598324630,             # night of 3.18.453 (open items): the day due and the amount in one cell, one line -- the balance so far was taken for what is open
                               59264905,              # night of 3.18.447: a balance of September, then only credits, the debits empty throughout
                               415844776,             # ... the headings of the day due and the amount in one: the same
                               408695249,             # ... no heading left at all: nothing read, and said -- by design
                               971291603,             # night of 3.18.443 (trial balances): January named in the columns' headings alone -- lines that do not add up counted as they stood
                               572347091,             # ... (other programs) after the column was chosen it asks what a minus is, by design; the test's own
                               38635784, 235099777, 904161263,  # ... (open items) the balance so far taken for an amount; debits and credits apart on page two
                               356002289]             # ... a page without a heading, as many columns but others: the invoice's day taken for the day due


def share(cases: Iterable) -> list:
    """Of the cases every run has, this process's: all of them, or -- a part of the night on all of a machine's cores
    (.github/all_cores.py) -- every n-th (KONTOR_FUZZ_PART "i/n")."""
    i, n = (int(x) for x in (os.environ.get("KONTOR_FUZZ_PART") or "1/1").split("/"))
    return list(cases)[i - 1::n]


def fuzz_seeds(name: str = "", fixed_env: str = "KONTOR_FUZZ_SEEDS", fixed_default: int = 40, found: List[int] = None) -> Iterator[int]:
    """The cases of a random test, one after the other: the fixed ones 0 .. KONTOR_FUZZ_SEEDS-1 (default 40; nightly.yml: 1000
    in its first job), those found before (FOUND), then new ones drawn anew every run from 1,000,000 on -- KONTOR_FUZZ_RANDOM of
    them, and more until KONTOR_FUZZ_MINUTES have passed since the test began (nightly.yml: as many as fit). A failure names
    its case ("seed …"); KONTOR_FUZZ_SEED=<number>[,<number>…] runs just those again. On GitHub the numbers go into the run's
    summary. (Many cases: conftest.LetGo keeps nothing of a passed one.) A slower test counts its fixed
    cases apart (fixed_env, fixed_default) and keeps its own found ones (the click paths: KONTOR_CLICK_SEEDS, 3 by hand; only at night on GitHub).
    Several processes at once (KONTOR_FUZZ_PART "i/n", share): each its own part of the fixed, the found and the new ones."""
    env = os.environ.get
    found = FOUND if found is None else found
    only = env("KONTOR_FUZZ_SEED")
    if only:
        yield from (int(x) for x in only.replace(",", " ").split())
        return
    fixed, new, n = int(env(fixed_env) or fixed_default), random.SystemRandom(), int(env("KONTOR_FUZZ_RANDOM") or 0)
    until = time.monotonic() + 60 * float(env("KONTOR_FUZZ_MINUTES") or 0)
    i, n_parts = (int(x) for x in (env("KONTOR_FUZZ_PART") or "1/1").split("/"))
    known = share(dict.fromkeys(list(range(fixed)) + found))
    done, had = 0, set(known)                            # (none twice: a night draws tens of thousands -- two alike are likely, and a case may keep a folder by its number)
    try:
        yield from known
        while done < n or time.monotonic() < until:
            seed = new.randrange(10 ** 6, 10 ** 9)
            if seed in had or seed % n_parts != i - 1:
                continue
            had.add(seed)
            yield seed
            done += 1
    finally:
        summary = env("GITHUB_STEP_SUMMARY")
        if summary and name:
            with open(summary, "a", encoding="utf-8") as f:
                old = sum(1 for x in known if x < fixed)
                f.write("- %s: %d feste, %d gefundene, %d neue Fälle\n" % (name, old, len(known) - old, done))


def in_batches(seeds: Iterator[int], n: int = 200) -> Iterator[List[int]]:
    """The cases n at a time -- for a test that judges many in one go (one start of node for all): gathered over all the minutes of a
    night they filled the machine's memory, and it stopped the run."""
    while True:
        some = list(itertools.islice(seeds, n))
        if not some:
            return
        yield some


@contextmanager
def case(seed: int):
    """A failure in a random case names it ("seed …") -- pytest on Python 3.9 (the night's run) does not show the subtest's seed."""
    try:
        yield
    except Exception as e:
        if "seed %d" % seed in str(e):
            raise
        raise AssertionError("seed %d: %s" % (seed, e if isinstance(e, AssertionError) else repr(e))) from e


def browsers_below(pid: int) -> dict:
    """The browser's processes started by this one (also by what it started): number -> seconds of the processor used so far."""
    kids, out, hz = {}, {}, os.sysconf("SC_CLK_TCK")
    for d in os.listdir("/proc") if os.path.isdir("/proc") else []:
        if d.isdigit():
            try:
                with open("/proc/%s/stat" % d) as f:
                    name, rest = f.read().split("(", 1)[1].rsplit(")", 1)
            except OSError:
                continue
            rest = rest.split()
            kids.setdefault(int(rest[1]), []).append((int(d), name, (int(rest[11]) + int(rest[12])) / hz))
    todo = [pid]
    while todo:
        for p, name, used in kids.get(todo.pop(), []):
            todo.append(p)
            if re.search(r"chrom|headless|webkit|MiniBrowser|WPE", name, re.I):
                out[p] = used
    return out


@contextmanager
def watched(where, minutes: float = 20, last: float = 60):
    """Nothing in here hangs for good: a call into the page waits without an end (Playwright's evaluate knows no time limit), and a
    part of the night that hung was ended by GitHub after five hours without a word (3.18.485). After `minutes` the browser is ended,
    the call fails, and the failure says where it stood (where(): the page just looked at), in which line, and whether the browser was
    at work (a loop in the page) or waited."""
    said, over = [], threading.Event()

    def look():
        if over.wait(60 * minutes):
            return
        before = browsers_below(os.getpid())
        if over.wait(3):
            return
        now = browsers_below(os.getpid())
        busy = max([now[p] - before[p] for p in now if p in before] or [0]) / 3
        said.append("hängt seit %g min: %s, Browser %s" % (minutes, where(), "rechnet (%d %%)" % (100 * busy) if busy > 0.3 else "wartet"))
        for p in now:
            try:
                os.kill(p, signal.SIGKILL)
            except OSError:
                pass
        if not over.wait(last):          # (not the page, then: Python itself -- ended as by Ctrl-C, pytest shows where)
            sys.__stderr__.write(said[0] + "\n")
            os.kill(os.getpid(), signal.SIGINT)

    t = threading.Thread(target=look, daemon=True)
    t.start()
    try:
        yield
    except Exception as e:
        if said:
            lines = ["%s:%d" % (os.path.basename(f.filename), f.lineno) for f in traceback.extract_tb(e.__traceback__) if os.path.basename(f.filename).startswith("test_")]
            raise AssertionError("%s, in %s" % (said[0], " > ".join(lines))) from e
        raise
    finally:
        over.set()
        t.join(10)
    if said:
        raise AssertionError(said[0])


def browser_wanted(name: str) -> bool:
    """GitHub's runs name the browsers they install (KONTOR_BROWSERS, tests/conftest.py): there such a one has to start -- a
    test that went on without it would be green without having looked."""
    return name in os.environ.get("KONTOR_BROWSERS", "").lower().replace(",", " ").split()


CATEGORY_NAMES = ["Zinsen", "Miete", "Tilgung", "Einnahmen", "Ausgaben", "Objekt A", "Objekt B", "Muster GbR", "Bank", "Steuern / Abgaben",
                  "Kauf/Verkauf", "Haus \u203a Hof", "A & B", "Umbuchung"]


def category_rows(rnd: random.Random, names: List[str] = None, most: int = 28) -> List[tuple]:
    """A category tree as MoneyMoney exports it, invented: rows (name, level, folder?, id) in its order -- few names, so many are
    named alike (below every folder, in one folder twice, a folder like a category), names with Kontor's own marks between levels
    in them, now and then a row without an id (a list read long ago). Only a folder has rows below it."""
    names = names or CATEGORY_NAMES
    pool = rnd.sample(names, rnd.randint(2, min(9, len(names))))
    rows: List[tuple] = []
    for i in range(rnd.randint(1, most)):
        deeper = bool(rows) and rows[-1][2] and rows[-1][1] < 4
        level = rnd.randint(0, rows[-1][1] + (1 if deeper else 0)) if rows else 0
        if deeper and rnd.random() < 0.6:
            level = rows[-1][1] + 1
        rows.append((rnd.choice(pool), level, rnd.random() < 0.35, "" if rnd.random() < 0.04 else "u-%d" % i))
    return rows


def category_tree(rows) -> List[dict]:
    """Rows (name, level, folder?, id) as Kontor holds MoneyMoney's categories once read (mm_bridge.read_names, mm_categories.with_paths)."""
    import mm_bridge
    import mm_categories
    return mm_categories.with_paths(mm_bridge.read_names([{"name": n, "indentation": d, "group": g, "uuid": u} for n, d, g, u in rows], ("name", "path"), keep=True))


def category_writings(cats: List[dict]) -> List[str]:
    """Every way a booking rule's setting could name one of these categories -- its id, its path as stored, as Kontor writes it,
    as MoneyMoney does, its name alone (both ways), with blanks around -- and some that name none."""
    out: List[str] = []
    for c in cats:
        parts = str(c["path"]).split("\\")
        out += [str(c.get("uuid") or ""), c["path"], " / ".join(parts), " \u203a ".join(parts), str(c.get("mm_path") or c["path"]), c["name"], str(c.get("mm_name") or c["name"]),
                "  " + " \\ ".join(parts) + " "]
    out += ["Gibt es nicht", "Muster GbR\\Gibt es nicht", "Gibt es nicht\\Zinsen", "\\", " / ", "u-", ""]
    return list(dict.fromkeys(out))


def uid(key: str) -> str:
    if key not in U:
        U[key] = str(_uuid.uuid5(_uuid.NAMESPACE_URL, "kontor-test/" + key))
    return U[key]


def _dt(d: date) -> datetime:
    # MoneyMoney exportiert lokale Mitternacht als UTC-Zeitpunkt (hier: UTC+1 -> 23:00 Vortag)
    return datetime(d.year, d.month, d.day, 0, 0, tzinfo=timezone(timedelta(hours=1))).astimezone(timezone.utc).replace(tzinfo=None)


def acc(key, name, indent, typ="Girokonto", group=False, balance=0.0, iban=None, bank="", portfolio=False):
    return {
        "uuid": uid(key), "name": name, "indentation": indent, "type": typ, "group": group,
        "balance": [[balance, "EUR"]], "currency": "EUR", "accountNumber": iban or "", "bankCode": bank,
        "iban": iban, "owner": "Inhaber", "portfolio": portfolio, "attributes": {},
        "refreshTimestamp": (_dt(date(2026, 11, 4)) if (bank or portfolio) else None), "icon": b"",
    }


# All names, amounts and numbers here are made up. The IBANs are the public sample IBANs from banks' documentation (some with
# a changed last digit for a second account), not real accounts of anyone involved.
def accounts_raw(balances: Dict[str, float]) -> List[dict]:
    b = balances.get
    return [
        acc("root", "Alle Konten", 0, "Kontengruppe", True),
        acc("priv", "Privat", 1, "Kontengruppe", True),
        acc("priv.liq", "Liquidität", 2, "Kontengruppe", True),
        acc("priv.giro", "Hausbank Giro", 3, "Girokonto", balance=b("priv.giro", 12000.0), iban="DE02120300000000202051", bank="12030000"),
        acc("priv.tr", "Broker Giro", 3, "Girokonto", balance=b("priv.tr", 3000.0), iban="DE02100500000054540402", bank="10050000"),
        acc("priv.anl", "Anlagen", 2, "Kontengruppe", True),
        acc("priv.depot", "Depot", 3, "Portfolio", balance=b("priv.depot", 85000.0), bank="10050000", portfolio=True),
        acc("priv.bet", "Beteiligungen", 2, "Kontengruppe", True),
        acc("priv.immo", "Immobilie Lindenstraße", 3, "Offline-Konto", balance=b("priv.immo", 420000.0)),
        acc("priv.bet.ga", "Beteiligung an Alpha GbR", 3, "Offline-Konto", balance=b("priv.bet.ga", -90000.0)),
        acc("priv.bet.gb", "Beteiligung an Beta GbR", 3, "Offline-Konto", balance=b("priv.bet.gb", -65312.27)),
        acc("priv.verb", "Verbindlichkeiten", 2, "Kontengruppe", True),
        acc("priv.darl", "Darlehen Lindenstraße", 3, "Darlehenskonto", balance=b("priv.darl", -300000.0), iban="DE02500105170137075030", bank="50010517"),
        acc("ga", "Alpha GbR", 1, "Kontengruppe", True),
        acc("ga.liq", "Liquidität", 2, "Kontengruppe", True),
        acc("ga.kk", "Stadtbank Kontokorrent", 3, "Girokonto", balance=b("ga.kk", 40000.0), iban="DE02701500000000594937", bank="70150000"),
        acc("ga.anl", "Anlagen", 2, "Kontengruppe", True),
        acc("ga.immo", "Immobilie Parkweg", 3, "Festgeldanlage", balance=b("ga.immo", 1500000.0)),
        acc("ga.verb", "Verbindlichkeiten", 2, "Kontengruppe", True),
        acc("ga.vd", "Verkäuferdarlehen", 3, "Darlehenskonto", balance=b("ga.vd", -1200000.0)),
        acc("ga.kap.a", "Kapitalkonto A", 3, "Darlehenskonto", balance=b("ga.kap.a", -120000.0)),
        acc("ga.kap.b", "Kapitalkonto B", 3, "Darlehenskonto", balance=b("ga.kap.b", -120000.0)),
        acc("gb", "Beta GbR", 1, "Kontengruppe", True),
        acc("gb.liq", "Liquidität", 2, "Kontengruppe", True),
        acc("gb.kk", "Stadtbank Kontokorrent", 3, "Girokonto", balance=b("gb.kk", 15000.0), iban="DE02701500000000594938", bank="70150000"),
        acc("gb.anl", "Anlagen", 2, "Kontengruppe", True),
        acc("gb.immo", "Immobilie Bahnhofstraße", 3, "Festgeldanlage", balance=b("gb.immo", 2800000.0)),
        acc("gb.verb", "Verbindlichkeiten", 2, "Kontengruppe", True),
        acc("gb.d1", "Darlehen Beta fest", 3, "Darlehenskonto", balance=b("gb.d1", -1100000.0), iban="DE02500105170137075031", bank="50010517"),
        acc("gb.d2", "Darlehen Beta variabel", 3, "Darlehenskonto", balance=b("gb.d2", -1500000.0), iban="DE02500105170137075032", bank="50010517"),
        acc("gb.kap.a", "Kapitalkonto A", 3, "Darlehenskonto", balance=b("gb.kap.a", -60000.0)),
        acc("gb.kap.b", "Kapitalkonto B", 3, "Darlehenskonto", balance=b("gb.kap.b", -60000.0)),
    ]


_tx_id = [100000]


def tx(acct_key: str, d: date, amount: float, name: str = "", purpose: str = "", category: str = "",
       counter_iban: str = "", booked: bool = True, comment: str = "", booking_text: str = "") -> dict:
    _tx_id[0] += 1
    return {
        "id": _tx_id[0], "accountUuid": uid(acct_key), "bookingDate": _dt(d), "valueDate": _dt(d),
        "amount": amount, "currency": "EUR", "name": name, "purpose": purpose, "category": category.split("\\")[-1],
        "categoryPath": category, "categoryUuid": "", "accountNumber": counter_iban, "bankCode": "",
        "booked": booked, "checkmark": False, "comment": comment, "bookingText": booking_text,
    }


ANNUITY_TEXT = "Annuität Darlehen - Darlehensvertrag Objekt Parkweg 7 (Urkunde 1234/2025)"
SELLER_IBAN = "DE02300209000106531065"


def ga_transactions(until: date, with_manual_interest_until: date = None, annuity=6000.0, extra=None) -> List[dict]:
    """Kontokorrent der GbR: Annuitaet am 1. jedes Monats ab 2026-01; Darlehen: Startbuchung 2025-12."""
    out = [tx("ga.vd", date(2025, 11, 20), -1250000.0, "Verkäufer", "Kaufpreisstundung"),
           tx("ga.vd", date(2025, 12, 15), 50000.0, "GbR", "Anzahlung")]
    y, m = 2026, 1
    while date(y, m, 1) <= until:
        out.append(tx("ga.kk", date(y, m, 1), -annuity, "Verkäufer", ANNUITY_TEXT, "Umbuchung", SELLER_IBAN))
        if with_manual_interest_until and date(y, m, 1) <= with_manual_interest_until:
            out.append(tx("ga.vd", date(y, m, 1), annuity, "GbR", "Annuität %02d/%d" % (m, y), "Umbuchung"))
            out.append(tx("ga.vd", date(y, m, 1), -3000.0, "Verkäufer", "Zinsen %02d/%d" % (m, y), "Zinsen"))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    for e in (extra or []):
        out.append(e)
    return out


def new_store(data_dir: str):
    """Tests only: an open store in data_dir with a fresh made-up key and no key file yet -- the setup's first password wraps
    this key (access.setup_key: the key in use), as the service does with a new one."""
    import storage
    return storage.Store(data_dir, os.urandom(32))


def all_that_came(area, i=0, fit=()):
    """The plain way to the payments that might be a lease's rent (arrears.Area.near): every one there ever was."""
    led = area._ledger
    return [(a, t) for a in led.accounts.values() if not (a.group or a.portfolio) for t in led.transactions(a.uuid, booked_only=False) if t.amount > 0 and t.id > 0]
