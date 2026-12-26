# Kontor – Help

Kontor is your digital CFO: the overview of your private wealth and the companies behind it. It turns your data in [MoneyMoney](https://moneymoney.app) into a balance sheet, a cash flow, a plan and a tax overview – for you privately and for each company separately – and books into your offline accounts by your rules. An [AI assistant](#assistant) that runs on your Mac only answers questions about it, remembers what you tell it and proposes changes – carried out only after your click. Everything stays on your Mac.

Kontor runs as a small service on your Mac; you open the interface as its own [Mac app](#app) from the Dock or in your browser at `http://127.0.0.1:8765/`. After the Mac restarts or after an update you sign in once – only that opens your data ([Security](#security)). This help is also available in Kontor itself (menu “Help”, searchable).

<a id="overview"></a>
## Overview

The start page: the most important charts at a glance – no tables and no plan values, from the completed months, on the Mac in three columns on one screen:

- **Net worth**: the last twelve completed months, beside it the figure and the change.
- **Asset structure**: the last completed month – on the left the assets as tiles, on the right what stands against them: net worth and debts on the same scale; in each tile its amount and the change against a year before (only where the balance a year before is known). No balance sheet total: for a company what is on no account is missing (stock, open invoices, provisions).
- **Monthly cash flow**: the last twelve completed months – income and other inflows up, expenses and outflows down; the dashed stroke shows the change in cash.
- **Net worth bridge**: where the change in net worth over these twelve months came from.
- **Wealth building**: per building block – equity stakes, real estate (net of its loans, where they are linked under Real estate), cash & investments, other debts – its value and its change over twelve months, split into money in/out (contributions, purchases, saving, repayment) and change in value. Where no balance of an account is known at the start, it says “unknown”.

A click on a chart opens its place in the balance sheet or the cash flow. At the bottom right, **To do** lists what there is to do (e.g. transactions without a category, accounts without a confirmed assignment, an available update) – a click on a point opens the page where it can be done. If nothing is open, the box is not there and wealth building takes its place.

**Help on every page**: the **?** beside the page title says in one sentence what the page does; a click on it opens its section of this help. The **?** at tables and charts lead to their own paragraph.

**Tables**: everywhere you choose **Months** (with annual totals) or **Years** only. Year columns are cumulative: flows as a sum, balances as the year-end value. The current month and the current year (not yet complete) are faded, plan values faded and hatched. The month view shows the current year and the one before; **‹ from 2025 ›** next to “Months / Years” starts it a year earlier or later (clicking an earlier month in the balance sheet chart adds it as well), “Years” shows all years. **Empty rows** (cash flow, planning) also shows rows without values. Every table has an **Excel** button: balance sheet, cash flow, planning (with projection and parameters), tax, transactions (as filtered, every match), portfolios, accounts and every property calculation.

**Right-click** a figure, a row or a column heading: **Copy value**, **Copy row** or **Copy column** (rows and columns as a table you can paste into Excel or Numbers); a chart: **Print chart…**. With the [AI assistant](#assistant) switched on, above them are **Explain briefly** – a sentence or two at once in a small box at the pointer, not in the chat – and **Ask in the chat**: the place then stands as a reference before your question, and a click on the reference goes back there and marks the figure or row. Holding shift shows the browser's menu instead.

**Printing**: ⌘P prints the page as it is shown – with all charts, without menu, switches and buttons, scaled to A4 landscape so nothing is cut off (wide tables: the part in view). At the top stands what is printed (page, area, for the cash flow the period), Kontor's version, when it was printed and how recent the data from MoneyMoney are. As a PDF: “Save as PDF” in the print dialog. A single chart you print with a right-click on it (see above).

![Overview](img/en/overview.png)

<a id="quick-search"></a>
### Quick search

One field for everything, like Spotlight: **Search** at the top of the menu or ⇧⌘K finds pages, settings, rules, areas, accounts, investments, tenants, categories, linked documents and help, and jumps there; it changes nothing.

<a id="reminders"></a>
### Hints by itself

Under **To do** Kontor also points out VAT returns due, fixed rates that end and cash falling below zero according to the plan; each kind can be switched off under **Settings → General**.

<a id="deadlines"></a>
### Deadlines & dates

All deadlines and dates of the next twelve months on one page, by month – VAT and tax returns, loans, leases, service charge statements, planned events and dates of your own; opened from the overview under **Next dates**.

<a id="kontor-and-moneymoney"></a>
## What MoneyMoney does and what Kontor does

The difference in one table:

| MoneyMoney | Kontor |
|---|---|
| Fetches transactions and balances from banks, portfolios and payment services. | Reads this data through MoneyMoney's scripting interface. Kontor never sees bank credentials. |
| Categorises transactions, manually or by rule – the only place for categories. | Uses these categories. What has none yet you assign in Kontor; Kontor enters it in MoneyMoney and proposes rules. |
| Keeps offline accounts: private loans, equity stakes, real estate, capital accounts. | Books only into such offline accounts according to your rules: mirror loan instalments and calculate interest, equity stakes and account mirrors of your companies. |
| Has no balance sheet, no planning, no tax overview. | Balance sheet per area, cash flow checked against the balance sheet, rolling plan, real estate calculation, annual tax overview, receipts, Excel export, AI assistant. |

What Kontor writes to MoneyMoney: only the category of the transactions you assign or a [rule](#categories-rules) you confirmed applies to, and bookings into offline accounts according to your booking rules. Kontor never changes bookings, the category tree or rules in MoneyMoney and never initiates transfers.

**Alpha**: pages shown faded and marked “Alpha” in the menu (currently Planning, Real estate and Tax) are usable but not fully tested yet – please double-check the figures there. So is the equity ratio in the balance sheet. All other pages are tested: Overview, Balance sheet, Cash flow, Categorise, Transactions & receipts, Auto bookings, AI assistant, Setup, Accounts & rules (with the booking rules), Settings (with MoneyMoney sync, updates and log) and Help.

<a id="setup"></a>
## Setup

Setting up Kontor – the first steps: the setup takes you through everything that is needed. The “?” next to fields explain briefly; a click on one (on the iPhone: a second tap) opens the matching section of this help.

**Where things are** – a rule of thumb: what sets your figures is under **Accounts & rules** (areas, accounts, balances, cash flow positions, booking rules, tax). How Kontor works is under **Settings** (General, MoneyMoney sync, Access, Receipts, AI assistant, Updates, Backup & reset).

**Setup** is a guided path through exactly these pages, all of which you also find later: all building blocks in a sensible order, each shows whether it is done and opens its page. On the very first start Kontor opens it by itself. Required are MoneyMoney, areas, accounts and cash flow positions – they build on each other –, the rest is optional and can be done any time. The setup contains only what you set up once: categorising is ongoing work (in the menu), the sync you set under Settings → MoneyMoney sync when needed, the planning assumptions on the Planning page. Once the required steps are done, **Finish setup** hides it from the menu; “Check setup” at the top right of Accounts & rules opens it again. There “Check setup” reads MoneyMoney and reports whether all accounts and categories your settings refer to still exist – for example after you renamed something in MoneyMoney.

![Setup](img/en/setup.png)

1. **App and appearance** (optional) – Kontor in a window of its own: “Open the Mac app”, keep it in the Dock and continue there ([As an app](#app)); “Adjust” leads to Settings → General with appearance and colour scheme.
2. **MoneyMoney** – MoneyMoney is running and unlocked; the first time, macOS asks whether Kontor may control MoneyMoney (Automation). Allow it.
3. **Areas** – which accounts belong together.
4. **Accounts** – confirm area, position and history of each account.
5. **Historical balances** (optional) – import the past history from MoneyMoney once.
6. **Cash flow positions** – where each category counts; with a recommendation for your categories in MoneyMoney. Kontor fills each category with a suggestion; check them and accept them with **Confirm and continue**.
7. **Booking rules** (optional) – loans, equity stakes, account mirrors.
8. **Real estate**, **Tax**, **Receipts**, **iPhone access**, **AI assistant** (all optional).

After that, “Create report” builds the first report. Choose the language (German or English) on the sign-in page, in the setup or under Settings → General. The appearance is set there too: dark (default), light or like the system – and a colour scheme: Neutral (default) or Flannel, Onyx, Cobalt, Signal, Brass, Forest, Bordeaux, each with two base colours and an accent colour, in light and dark, each with a look of its own and colours of its own for the positions (Onyx, Flannel, Brass, Forest and Bordeaux with solid surfaces and fine lines in a metal tone; Onyx and Flannel plain and almost colourless; Onyx, Flannel and Bordeaux fully matte: without light and gradient, a fine line around cards, tables and charts); plus and minus stay green and red, printing is neutral. All of it per device and at once, without saving.

<a id="app"></a>
### As an app

On the Mac, Kontor builds an app of its own (`Kontor.app` in the program folder; the installation opens it): a window just for Kontor, without tabs and address bar, also opened through Spotlight. **Open the Mac app** is in the setup (step 1) and under Settings → General → As an app; to keep it in the Dock: right-click its icon → Options → Keep in Dock. In the app the menu leads everywhere (a two-finger swipe does not page back), exports and backups go to your Downloads folder, the icon in the Dock shows how many auto bookings are waiting (can be switched off under Settings → General → Number in the Dock), and macOS asks for the microphone only once ([Dictating](#assistant-dictation)). It shows Kontor only: links to elsewhere open in the browser.

If the app cannot be built (it needs Apple's command line tools), Kontor shows the way through the browser instead – Safari: File → Add to Dock; Chrome and Edge: “Install as an app”. On the iPhone: in Safari, Share → Add to Home Screen ([Access from iPhone](#iphone)).

**Keyboard shortcuts**: ⇧⌘K opens the [quick search](#quick-search), ⌘K shows or hides the assistant, ⌘S saves the booking rules (settings save themselves with every change), ⌘P prints, ⌘R reloads the page. ⌘F searches – in the help and under Transactions & receipts in their own search field (in the help word by word, the way you would say it – “repay a loan”, “forgot password” –, each word in its forms; the search goes straight to the best-fitting section, ↩ or ⌘G to the next match, ⇧↩ or ⇧⌘G to the previous one), elsewhere in the Mac app with a find bar (matches marked and counted; ⌘G and ⇧⌘G or ↩ go to the next and the previous one, esc closes it). Reliably only as an app – a browser mostly keeps these keys for itself: ⌘L locks, ⇧⌘R syncs with MoneyMoney, ⌘1 to ⌘9 open the pages in the order of the menu. The Mac app also has a menu bar, among others with ⌘, for the settings and ⌘+, ⌘− and ⌘0 for the size of the display. Where a shortcut works, the button's tooltip names it. esc closes what is open – side panel, confirmation question, the menu of a right-click and, in a narrow window, the menu on the left.

<a id="quit"></a>
### Quit Kontor

Settings → General → Quit Kontor (only at the Mac, after signing in) stops everything Kontor does in the background – sync, booking rules, the assistant – until you open Kontor again on this Mac (Mac app, browser), which starts it completely.

<a id="areas"></a>
### Areas

An area is a set of accounts with its own balance sheet, cash flow, plan, tax overview, transactions and receipts – for example “Private” and one per company. Adding a business, a partnership (GbR) or a GmbH: as an area of its own of the type “Company” (“Add area” at the bottom of the list). Suggestion: each top-level account group in MoneyMoney. You can assign, merge or leave out accounts and groups freely. One area is the main area (private); it is preselected on opening. Companies (GbR, GmbH, UG…) get a type and your share – Kontor uses the share for your stake and for tax. Type and main area are prefilled from the names; please check. Use ▲ ▼ to set the order in which the areas appear in the bar at the top. Areas can be added, renamed, deleted, merged or assembled from individual accounts and groups; accounts that belong to no area count nowhere.

<a id="letterhead"></a>
### Letterhead

Each company's letterhead – kept once under Accounts & rules → Areas: name, address, register, tax number, the bank from an account in MoneyMoney, a logo on this Mac, place, greeting and colour – heads every document Kontor writes for it (DIN 5008, in Futura on the Mac, else Helvetica, embedded where the font allows it), kept under *Export/Dokumente* in the receipt folder; “Muster ansehen” shows a sample.

<a id="accounts"></a>
### Each account: area, position, history

Each account gets an area, a position in the balance sheet (the kind of account: cash, securities, loans…) and a history source – assign and change them under Accounts & rules → Accounts. Kontor suggests everything; dashed means a suggestion, solid your choice. Once saved it stays fixed: renaming or moving in MoneyMoney changes nothing. New accounts appear as “new” until you confirm them. Accounts appear everywhere in MoneyMoney's order.

![Accounts](img/en/accounts.png)

**Positions** (balance sheet rows, ordered by availability). For each account you choose how quickly and without a discount it turns into money – or whether it is a debt:

| Position | What belongs there |
|---|---|
| Cash | Current account, overnight money, credit card – available immediately |
| Securities | Portfolios with stocks, funds, ETF/ETC, derivatives, plus crypto and precious metals – sellable within days, with price risk |
| Term investments | Fixed-term deposits, P2P loans, building savings, life and pension insurance – before the end only with a waiting time or a discount; not counted as available |
| Real estate, equity stakes, tangible assets | tied up long-term; equity stakes include credit balances on capital and shareholder accounts (shareholder loans too) |
| Receivables | Loans to others, deposits |
| Liabilities | Loans, credit card debt, debts on capital accounts |
| outside net worth | Guarantees & sureties, “Do not include in balance sheet” |

Rule of thumb between securities and term investments: cash within a few days without a discount? Then securities, otherwise term investments. Kontor suggests a position – by portfolio, account name (e.g. “Immobilie”, “Darlehen”, “Kapitalkonto”, “Aval”, “Bauspar”), account type and group in MoneyMoney. Loans and deposits count as receivables when in credit and as liabilities when in debt. Capital and shareholder accounts (shareholder loans too) count as equity stakes when in credit – it is risk capital that bears losses and only comes back when you leave – and as liabilities when in debt: in the company that is a debt to the shareholder. The value of an equity stake is then your share of the rest; together with the capital account that is your whole share, even with unequal contributions.

**Display**: “By activity” hides accounts without balance or transactions for N months; “Always show” or “Hide” fixes it. Hidden accounts still count in all totals.

<a id="history"></a>
### History of an account

Where an account's month-end balances come from – its balance in the past, month by month:

- **Transactions** (default for bank accounts): month-end balance = today's balance minus all later booked transactions – the way MoneyMoney calculates it too. Pending transactions do not count. Before the first transaction there is no balance – unless the account existed earlier at 0 (balances imported from MoneyMoney or your own, all 0, and no opening balance of its own): then 0 from there on.
- **Balances**: entered or imported balances are anchors; Kontor calculates the months in between from the bookings. Differences appear in the cash flow as “Balance correction”.
- **Portfolios**: have no bookings. Kontor uses the balances imported from MoneyMoney and records each month itself afterwards.

Kontor estimates nothing. Clicking an account in the balance sheet opens its history panel with chart, month-end balances and checks; there you can enter balances or import them from a file. For portfolios, the holdings (quantity, value, gain/loss) are shown at the top.

The panel also checks the backward calculation: opening balance before the first booking in MoneyMoney, pending transactions, negative balances on accounts that cannot go below zero. Portfolios without imported history show “unknown before …”.

**Balances from a file** (Accounts & rules → Balances or the history panel): CSV or Excel (.xlsx), as a list (date, account, balance) or as a table with reference dates in the header row or the first column. In a list the figure beside the account's name is the balance – with several columns of figures the one whose heading names it (Saldo, Kontosaldo, Endsaldo, Kurswert; in English balance, closing balance, market value), otherwise none. In a table without a column for account names, only a heading that is called exactly that counts as the balance column (Saldo, Kontostand, Stand, Betrag, Wert; in English balance, value, amount); any other heading above figures is the name of an account (Depotwert, Wertpapierdepot). With a comma as separator, an amount with a comma (1,234.56 or 1234,56) can look like two figures: if a row has several figures, Kontor reads them only when the header row names each of these columns as an account (Datum,Giro,Depot) – otherwise it refuses the file instead of reading an amount wrongly. With a semicolon as separator or as an Excel file this question does not arise. Imported accounts are then set to “Balances”.

![History of an account](img/en/account_history.png)

<a id="balances"></a>
### Historical balances

Loading old balances: MoneyMoney does not provide the history of balances through its interface – especially for portfolios the past would be missing. So Kontor reads it once from MoneyMoney's database file: quit MoneyMoney, “Show in Finder”, drag the file `MoneyMoney.sqlite` into the window (upload the database) and enter the MoneyMoney password in a macOS window. Kontor only receives a key derived from it, decrypts only in RAM, checks the values against the current balance and stores only month-end balances, for portfolios also the value per day (for the chart above the transactions), encrypted. Nothing is changed in MoneyMoney.

**Names of the securities** (optional): after the import, another step appears below. If MoneyMoney knows a security only by its ISIN, you can have its name looked up. On a click, Kontor looks up the names once at OpenFIGI, a freely accessible directory of securities. Only these ISINs are sent (you can expand the list beforehand) – no amounts, quantities, accounts or names. It happens only on your click, never on its own (all outside connections: [Security](#security)). The step also lists all securities with an ISIN and their names (from MoneyMoney, otherwise looked up); there you can change names or fill in missing ones. Changed and looked-up names are stored separately – nothing changes in MoneyMoney – and can be removed again.

Importing again replaces all balances imported so far – no reset is needed beforehand. Securities for which MoneyMoney no longer keeps a name or an ISIN (often ones sold long ago) are called “Unnamed 1, 2, …” and cannot be looked up. If the portfolio holds just a single security, in the past as today, the history without a name counts towards it.

**After that Kontor records itself**: bank accounts are calculated exactly backwards from the transactions anyway. For portfolios Kontor notes the current value on every read. The service runs in the background, even without an open Kontor window – after the Mac restarts or after an update, once you have signed in to Kontor –, and reads within about 20 seconds as soon as MoneyMoney is open and unlocked – a quick look at MoneyMoney is enough. Each value counts for the month in which MoneyMoney retrieved it from the bank. If MoneyMoney retrieved data while Kontor was not running, or a month is missing, Accounts & rules → Balances points it out; it also shows per portfolio from when Kontor knows values.

<a id="setup-loans"></a>
### Setting up loans

How to keep a loan in MoneyMoney so that balance sheet, cash flow and tax add up – for borrowed money (liability) and lent money (receivable, the signs reversed):

- **With an account of its own at the bank in MoneyMoney** (a mortgage that MoneyMoney fetches, say): nothing more to do – the bank books payout, repayment and interest, Kontor finds the counter-bookings.
- **Otherwise create an offline account** in MoneyMoney – for a private loan from family or friends, a vendor loan or a bank loan that MoneyMoney does not fetch – and choose the position **Liabilities** under Accounts & rules → Accounts (lent: **Receivables**).
- **Payout**: for the money arriving on the bank account, the counter-booking in the loan account (borrowed: minus). In the cash flow this appears as **Loans taken up** under Financing.
- **Instalment**: for every payment, the counter-booking with the **full instalment** in the loan account, plus the month's interest as a booking of its own there (borrowed: minus, “Zinsen” in the text). Kontor then shows repayment (instalment minus interest) and interest per loan, and the remaining debt is right. If a loan is charged more interest in a month than is credited to it (bullet loan, deferred, an instalment below the interest), the debt grows: the rest appears under Interest and, in the same amount, as **Loans taken up**. Interest you receive on a loan you **lent** and book in the receivable account counts under Investing → Investment income.
- **Only the repayment part credited**: if a loan account credits only the repayment part and does not book the interest at all, Kontor splits the instalment itself: the credit is the repayment, the rest of the instalment is the interest. For that, two things must be clear. First, which loan the instalment belongs to: the IBAN of the loan account says so; otherwise, as long as the instalment has no category of its own (none, “Umbuchung” or one for repayment), the loan account's number in the text or a word such as “Darlehen”, “Tilgung”, “Annuität” or “Kreditrate” – with several loans in the area, together with a word from the account's name that no other loan carries. Second, the matching credit: at most five days from the instalment, smaller than it (at least one twentieth), without a category of its own, and the loan account holds no interest or fee booking in these days. Capital accounts and deposits are not loans. If any of this is not clear-cut, it stays as before: the instalment under “Unclear” or the expenses, the credit as a change in value. Interest recognised this way is not a booking: it does not count as a property's interest on debt (tax, plan/actual).
- **Category**: not needed – Kontor finds the counter-booking by the amount (at most three days apart, with “Umbuchung” on both sides up to a week). “Umbuchung” fits. No income or expense category on the bank booking: it then counts as income or expense, the counter-booking as a change in value. No words such as “Zins”, “Gebühr” or “Provision” in the text of the counter-booking – such bookings count as interest.
- **Without manual work**: the booking rule for [Loans](#rules-loans) recognises the instalment, books it as repayment into the loan account and the interest every month; only the payout you book yourself. What you have already booked by hand counts as booked.
- **Categorising interest** (without a loan account or transferred separately): a category with “Zins” in its name, such as “Ausgaben › Zinsen” – interest paid counts under Financing → Interest, interest received under Investing → Investment income, whatever the parent category. Two categories for interest received and interest paid: the total of a category decides where all of it counts (overnight-money interest and loan interest in one would be netted). [Cash flow positions](#categories-positions) shows where it counts. Per loan and as interest on debt for [tax](#tax), only interest booked in the loan account counts.
- **With no account at all**: the categories Darlehen › Tilgung and Darlehen › Zinsen ([Recommended categories](#categories-tree)); a payout under Tilgung counts as a loan taken up. A remaining debt is then not in the balance sheet.

<a id="setup-property"></a>
### Setting up a property

How to buy a property – flat or house – and book it in MoneyMoney: purchase, financing, rent and costs.

- **The property's account**: an offline account in MoneyMoney with the position **Real estate** (Accounts & rules → Accounts). Its balance is the value in the balance sheet; value adjustments you book there without a category (change in value).
- **Purchase price from your own account** (your own money): the counter-booking in the property's account – in the cash flow an investment in real estate.
- **Loan paid out straight to the seller or notary**: the money passes through none of your accounts – book it on both offline accounts, minus in the loan account and plus in the property's account, both with the category “Umbuchung”. Nothing appears in the cash flow (no money flowed from you), the balance sheet shows debt and value. Without a category there would be two opposite changes in value. The loan itself you keep as under [Setting up loans](#setup-loans).
- **Costs of purchase** (real estate transfer tax, notary, land registry, broker): either as a counter-booking into the property's account – then they belong to its value – or under a category such as “Sparen & Anlegen › Kaufnebenkosten”: Kontor counts them as an investment, not as costs, and without a [target account](#positions-recipients) as money that leaves your wealth. This also holds under the property's own category: “Vermietung › Parkweg › Kaufpreis” and “… › Kaufnebenkosten” Kontor recognises by the name as a purchase, not as costs of the property – in the cash flow, in the property's plan/actual and in the tax overview (acquisition costs are not income-related expenses, they run through depreciation).
- **Rent deposit**: a deposit you receive from the tenant is not rent but money you owe. Cleanest is an offline account “Kaution ‹tenant›” with the position **Liabilities** and, for the money arriving, the counter-booking there (minus) – in the cash flow a loan taken up, a repayment when it is returned, and the balance sheet shows the debt. If you put it into a deposit account of its own at the bank, that is an ordinary transfer. Without an account, a category with “Kaution” in its name works too (such as “Vermietung › Parkweg › Kaution”): Kontor counts it as a loan taken up and a repayment, not as rent – also in plan/actual and in the tax overview. If you pay a deposit yourself as a tenant, “Mietkaution” counts under Saving & investing (you get it back); as an account: position Receivables.
- **Rent and costs**: per rented property a category under **Vermietung**, such as “Vermietung › Parkweg › Miete” and “… › Hausgeld” ([Recommended categories](#categories-tree)); [Tax](#tax) reads the same pattern. Lived in yourself: the category “Wohnen”.
- **Return and plan**: under [Real estate](#properties) a calculation per property; linked with the property's account, the loan accounts and the rental category, it compares plan and actual. In the planning it goes on from the actual state: remaining debt and value start at what the accounts show – so a special repayment the calculation does not know lowers the planned interest (with annual settlement from the next January) –, instalment, interest rate and value development come from the calculation. Under Accounts & rules → Tax you assign each loan to its property (interest on debt).

<a id="sync"></a>
## Sync

The data has two stages: **Banks → MoneyMoney** (MoneyMoney fetches from the banks) and **MoneyMoney → Kontor** (Kontor reads from MoneyMoney). Both times are shown at the bottom left. “Sync” (as an app: ⇧⌘R) reads immediately and updates everything; automatically Kontor reads every 30 minutes (adjustable) and as soon as MoneyMoney has new data – only while MoneyMoney is running and unlocked (Kontor does not start it itself). After the Mac restarts or after an update, syncing waits until you have signed in to Kontor once.

![Sync](img/en/sync.png)

- **Quick read**: a sync only reads the transactions of the last 30 days and takes older ones from the last complete read.
- **Check**: Kontor checks every balance. If it does not match the transactions read, something older changed in MoneyMoney – e.g. a late booking with an old date or a deleted transaction. Then Kontor reads everything at once (at most every 12 hours).
- **Complete read**: every 30 days (adjustable) and with “Read everything again” – also at once when the category tree in MoneyMoney changes or newer transactions get another category (then you probably re-sorted older ones too). Kontor's own bookings need none: Kontor keeps them until then. Only a single changed category of a transaction older than 30 days appears just then – use “Read everything again” for that.
- A bank refresh without new data does not trigger a recalculation.
- **Read transactions** (Settings → MoneyMoney sync): how far back Kontor reads; 0 = all (recommended).

Settings → MoneyMoney sync reports accounts MoneyMoney has not refreshed for more than a day (with the number of days). There, side by side, are **Sync now** (reads at once, checks the booking rules, recalculates) and **Read everything again** (reads all transactions completely – only needed when something older changed in MoneyMoney), and the way to the [log](#log).

**Online or offline** (Accounts & rules → Accounts, column “Type”): online accounts are refreshed by MoneyMoney from the bank, offline accounts you keep by hand (loans, equity stakes, real estate…). Kontor needs the difference for two things: it books only into offline accounts, and only online accounts count for how current the data is – MoneyMoney gives an offline account a new refresh time after every booking, which would otherwise look like a refresh. Kontor recognises the type itself (never refreshed, without bank and account number, created as offline account or booked by Kontor); the tooltip names the reason and, for online accounts, the last refresh. Change it only where Kontor is wrong – say an account kept by hand with a bank code entered; the change applies at once. If MoneyMoney is closed or locked, nothing happens – the next sync catches up.

<a id="balance-sheet"></a>
## Balance sheet

The balance sheet shows the assets of an area by position – what you have (assets) and what you owe (liabilities); the difference is equity, your net worth – month by month or year by year, with a plan up to December of the last plan year: the main chart at the top, the table below it (so opening rows does not move the chart) and three single charts at the bottom (movable with the arrows). **Months or years** (top left) applies to all of them.

![Balance sheet](img/en/balance_sheet.png)

**Ranges and display**

- Values are balances at month end; the current month shows the current balance.
- The charts end with the last completed month and count from month end to month end: in November, “1 Y” runs from October of the previous year to October, so the change covers exactly twelve completed months. The first and the last month are always labelled on the time axis; the value applies to the end of the range, the change (in € and %) since its start – in the main chart too, only the balance sheet shows no value and no change. The shortest range is one month (change to the previous month).
- To the right (by swiping or with “All”) follows the current month, dotted and with a soft shade leading over – actual data is already coming in –, then the plan, dashed and shaded. The dashed vertical line marks the end of the last completed month. In the table the current month or year is faded, the plan faded and hatched.
- Colours: positions by availability, from cash (green) to equity stakes (violet) – that is in the colour scheme Neutral, the others have their own; accounts in variations of their position's colour (hatched from the eleventh account), the same in the table and the charts. Net worth is golden; the golden dash in front of it in the value tip and in the table stands for its line.

**Purchasing power** (switch at the top): the table and all charts of the balance sheet in today's money – an amount from the past is shown as what you would have to pay today for the same. The small tag next to it names the month in whose money the figures are; on hover, up to when the index is known. Ratios, side panels and all other pages stay in actual amounts; Excel follows the setting.

- **Calculation**: Kontor converts past months with the consumer price index of the Federal Statistical Office of Germany (from January 1991, before that “–”), the months after them – the plan too – with the inflation you enter under [Planning](#planning) (default 2%); so the plan, which is calculated with the same rate, joins without a jump.
- **Index**: it comes with Kontor. As long as the switch is on, Kontor fetches new monthly values from the Bundesbank by itself (fixed address, in the sandboxed reader, at most once a day, checked before they count) – nothing of yours goes out.
- **Source**: Federal Statistical Office of Germany (Destatis), Data licence Germany – attribution – version 2.0 (Datenlizenz Deutschland – Namensnennung – Version 2.0), via the Deutsche Bundesbank; the conversion is Kontor's own calculation.

<a id="balance-sheet-table"></a>
### Balance sheet table

- Click the **name** of a position to expand its accounts (**▸** in the header cell: all positions; **▸** in front of a portfolio: its securities). Click the name of an account to open its history (view and edit month-end balances); a second click closes it again; the same for a security.
- Click a **value** to make its area and month light up briefly in the main chart (the chart moves to the month if needed) – and to open or close the row of a position, a portfolio or the net worth as well. Clicking a month heading moves the chart so that the month sits exactly above the column; so does a click on a net worth value, and its dot in the chart blinks briefly. The single charts keep their length and end with that month – so they show the change up to it. The page itself stays put. Hovering over a name marks the same area in the chart.
- The **eye** in the header cell (only when there are any, with a count) also shows empty accounts and securities and those hidden by activity – they are always counted. What counts as hidden is set under [Accounts & rules → Accounts](#accounts) (column “Display” and “By activity … months”, default 12); securities without a value in that period count as hidden too. “(9/12)” means 9 of 12 are shown.
- **Portfolios**: past months from the balances read from MoneyMoney (otherwise from Kontor's monthly record), the current month from MoneyMoney; what the securities do not explain is shown as “Other”. Hovering over a security always shows MoneyMoney's name and the ISIN, and whether the name was looked up or changed. Rename accounts in MoneyMoney – Kontor takes the names from there.
- Year columns show the balance at year end (the current year: today, with “Plan” the planned December). The month view has no year columns – they would only repeat December; a thin line separates the years.
- Drag the right edge of the first column to make it wider or narrower (double-click: default width); the width is part of the view.
- **Equity ratio** (alpha; a click on “Net worth” opens the key figures below it): how much of your assets you own free of debt – equity ÷ (equity + debts). Looking through your companies: their debts count with your share (areas) if the stake is entered under Accounts & rules → Booking rules (section “Equity stakes”), otherwise the ratio would look too good, because the bank loans sit there. Debts are accounts with a negative balance; capital and shareholder accounts are equity, equity stakes themselves never debts. How you book capital accounts changes nothing. Equity stakes without this entry count with their value only; if accounts of a company are in no area, the ratio is unknown. A click shows the month's calculation step by step.
- Below net worth, guarantees & sureties (not in net worth) are collected in one expandable row.
- **Cash in transit** (money that is under way across a month end): If the two bookings of a transfer between your own accounts fall into different months (debited on the 31st, credited on the 1st), the amount counts as “Cash in transit” to cash at the month end – otherwise net worth would briefly look too low. A click on the name shows the detected booking pairs, a click on a month only those under way at its end.

<a id="balance-sheet-chart"></a>
### Main chart

Any of the four charts can be the large one: the ⤢ symbol in a small chart swaps it with the large one (default: the balance sheet).

- Range depending on the view – months: 6 months, 1, 2 or 3 years (default 1 year); years: 1, 3, 5 or 10 years (default 3 years) –, all or a number of months of your own.
- As the balance sheet, the main chart also shows about a third of the range ahead: the current month and the plan (with 1 year the current month and three plan months, with 3 years twelve months). **Plan** left of the ranges turns this off; the setting is part of the view. The number in the field next to it counts the months up to the last completed one, the plan comes on top. The amount axis has at least five grid lines.
- The areas are stacked so that each one lies as steady as possible: at the zero line sits what has been there longest and moves least; what comes later, drops out, changes its sign or swings strongly lies on the outside. So a new loan goes below the old one, which runs on unchanged. The accounts of a position stay together; if nothing visible changes, the order of the table applies. What counts is the whole period – zooming does not reorder.
- Hovering shows the month's values in a slightly see-through tip; the area under the pointer and its row in the tip stand out. Over the month axis the values appear without marking an area.
- A click on an area works as in the table: a position opens into its accounts, a portfolio into its securities; a click on an account or a security closes the position again. Afterwards, what opened is marked until the mouse moves. A click beside it or on the month axis jumps to the month in the table.
- Swipe (on the month axis too) to pan, pinch to zoom, drag to select a range, double-click beside the areas to enlarge. On the amount axis the wheel zooms the value range in/out and dragging up/down moves it (on the iPhone: one finger moves it, a second one zooms), a tap or click there makes it automatic again. On the iPhone two fingers pan and zoom, one finger shows the values. The same applies to the single charts.
- **Align with table**: every value sits right above its column. The chart scrolls with the table, swiping or dragging on the chart scrolls the table, and the scale follows the visible columns. The value tip is dropped – the values are right below.

<a id="balance-sheet-charts"></a>
### Single charts

Below the table:

- **Balance sheet** (when another chart is the large one): without the value line, a little taller instead.
- **Net worth** alone, with the average per month, the high and the low below. Hovering shows just the month and the value.
- **Selection**: the sum of freely chosen positions (default: cash, securities and term investments – savings & investments). The title names the selection in words – typical combinations by their name, otherwise combined like “Savings & investments + Liabilities” or “Net worth excluding Equity stakes”, with shortened words when space is short; the line has the positions' mixed colour. The names build up step by step – hovering over the title shows the same, there only with the positions the area has:

```
  Cash
+ Securities
= Liquid assets
+ Term investments
= Savings & investments
+ Equity stakes
+ Receivables
= Financial assets
+ Real assets (Real estate + Tangible assets)
+ Other
= Gross assets
+ Liabilities
= Net worth

Tied-up assets = Gross assets − Liquid assets
```

Financial and real assets are split as in the Bundesbank's statistics: equity stakes count as financial assets, even if the company holds real estate; crypto and precious metals sit under securities in Kontor and so in financial assets. There is deliberately no “current assets” – that depends on how long you mean to hold something, not on how fast it turns into money.

- **Composition** of a chosen position by account (stacked). **Holdings** next to it breaks portfolios down into their securities (only where available); below, accounts or securities can be deselected one by one – the line of the position stays, and hovering also shows the sum of the selection.
- Each has its own range (depending on the view 6 months, 1 or 2 years or 1, 3 or 10 years) and an axis that adapts to the visible values (at least four grid lines) – so you can see the development even when large positions such as receivables and liabilities cancel each other out in the chart above. The area reaches to the zero line, so upwards for negative values. The value tip is slightly see-through so the line beneath stays visible. Below the range buttons stands the length of the range shown (beyond two years in years and months, e.g. “2 years 8 mo.” or “2½ years”) – the value and the change refer to it; after zooming, a button is marked again as soon as the length matches.

**Layout and saving the view**

- The small arrows **↑ ↓** in the header of the table and of the main chart (on hover) move them up or down, also below the single charts.
- What you change while viewing (months or years, ranges, plan, expanded rows, the eye, width of the first column, layout, which chart is large, selections in the charts) lasts only until the page is reloaded. **Save view** (top right, next to Excel) keeps the current view on this device, separately for months and years (e.g. months with 2 years, years with 10 years). The one saved last opens at the start; switching between months and years takes their saved ranges. Ranges always end with the last completed month, and the table shows the current month as always. **Reset view** restores Kontor's default. The area is not affected. Which accounts or securities you deselect in a chart always lasts only until the page is reloaded: Kontor does not keep their identifiers in the browser.

<a id="cash-flow"></a>
## Cash flow

Where the money goes – income and expenses as a cash flow statement, for every area in the same outline, so that private, partnership and limited company can be compared:

| Section | Content |
|---|---|
| **Surplus** | **Income** minus **expenses** of everyday life or business (for companies the operating cash flow; unlike a cash-basis profit statement without depreciation and without interest paid), each by fixed positions (earned income, revenue, rental income, housing – “Premises” for companies –, staff, taxes, VAT…); in them your MoneyMoney categories. Interest and dividends do not count here: received ones under investing, paid ones under financing – that is what the German standard for the cash flow statement requires (DRS 21, without an option; binding for group accounts and companies with securities on the stock exchange, for all others the accepted rule), and Kontor keeps it the same in every area, in private too. So the surplus shows what work or business earn by themselves. |
| **Investing** | Buying and selling assets, by kind: real estate (with costs of purchase), securities & deposits, equity stakes, loans granted; below them the single accounts. The money leaves the bank account but stays wealth. On top of that **investment income**: what your assets yield – interest received, dividends and profit distributions; they increase net worth and are planned like income. |
| **Financing** | Payments to and from lenders and owners, by kind: loans taken up, repayment, interest, for companies partners' contributions and withdrawals; below them the single loans. A loan paid out is a loan taken up, not a “negative repayment”. |
| **Free cash flow** (FCF, from the level “Positions”) | surplus and investing together: what is left after living costs and investing – or, if negative, what had to be financed |
| **Change in cash** | the three together (and what is unclear); opened: the cash at the start and at the end |
| **Changes in value** | what changes without a payment: prices of portfolios, value adjustments, corrections by hand, [investments without target account](#positions-recipients) |
| **Change in net worth** | surplus, investment income, interest, contributions and withdrawals, changes in value – investing, taking up and repaying loans only reallocate |

A row shows only where there is money in it. How far the table is opened you choose in its header cell, right above the triangles, with four symbols – the deeper indented, the further opened (on the iPhone the large triangle there opens a level further with each tap, and finally closes again): **Main lines** (only the three cash flows, cash and changes in value), **Overview** (the three cash flows with income, expenses and the kinds of investing and financing – the whole cash flow on one page), **Positions** (with the positions, accounts and loans) or **Details** (down to the MoneyMoney categories). It opens on the main lines, with income and expenses already open. Every row with ▸ also opens and closes by itself – with a click on its name or a double-click (or a long press) on one of its figures.

A click on a figure shows the transactions behind it in a side panel, also for rows that sum up others (everything unclear in a month at once, say, or a transfer whose counter-booking is missing); the cash flow stays, “Open in Transactions & receipts” leads to the page with the filter, to correct something, say. Figures without transactions behind them (plan, valuations) cannot be clicked. Movements carry their sign (+/−), balances none. “Change in net worth” opens to its start and end like cash. The “?” at a row explains it.

**Plan** (at the top) appends the plan values on the right; off = actual values only. When it opens, the last completed month is in view: depending on the width, beside it the current month, the month before and from four columns the first plan month (from eight the first two).

Every transaction counts exactly once.

**Transfers** between your own accounts never count as income or expense. A category named “Umbuchung”, “Übertrag” or “Eigene Konten” is recognised, also with an addition in brackets such as “Umbuchung (Tagesgeld)” – also as a subcategory of a property: it then counts neither as its rent nor as its costs. One with another name you set to “Transfer” under cash flow positions. Kontor finds the counter-booking of each transfer – by the mark of its own bookings (the repayment names the payment), by the counterparty's IBAN (same amount, at most five days apart) or, for the category “Umbuchung” and for offline accounts, by the amount (at most three days; up to a week when both bookings have the category – PayPal, say, books on the day of purchase and the bank days later). Two transfers on the same account that undo each other in the same month (a top-up booked back) together count as nothing.

Payments into another area are **contributions or withdrawals** – unless you paid for something: with a category whose position you chose or whose name clearly says it (your salary from your own company, rent to your own partnership) they count in that position; without a category Kontor estimates from the purpose. A category Kontor does not recognise for sure and you did not assign is marked “between areas” under cash flow positions – its proposal “Other …” does not apply to these payments yet. If you hold an equity stake in a company, the difference between the money paid in and the value of the stake shows under changes in value.

Accounts in a **foreign currency** are not converted; the balance sheet shows them outside net worth, their amounts are in no euro total (not in Tax, categories or the totals of transactions found either) – under Transactions & receipts each such amount has its currency in front of it, under Tax & bookkeeping a note says which accounts are missing.

If an account starts later with an **opening balance** in MoneyMoney, that counts as a transfer when another bank account shows exactly the opposite amount in the same month (say, the remaining debt of an old card), otherwise as a row of its own, “Opening balance”, under changes in value.

The **check against the balance sheet** compares every month: the change in cash with that of the liquid accounts, the change in net worth with that of the balance sheet. When everything matches to the cent, there is no mark; where a month differs, a small “✱” stands at the figure, and a row “Check against the balance sheet” gives the difference (each inside its opened row, before the figure at the end – it is added); hovering over it names the reason – for example money in transit to a loan over the month end, or a category set to “Leave out”; a click shows the reasons and the bookings behind them in the side panel. What Kontor cannot assign with certainty – such as a transfer without a counter-booking – shows under “Unclear” and counts with its amount.

Which position a MoneyMoney category counts in, Kontor proposes from its name; you change it under [Cash flow positions](#categories-positions) (Accounts & rules, or the gear in the header cell of the cash flow table). Transactions **without a category** are estimated: first from your categories so far (same counterparty, same purpose), otherwise from words in name, purpose and booking text (such as “Gehalt”, card settlements; for the tax office Kontor separates wage tax – part of staff for companies –, VAT and other taxes). They show in the position as “no category, estimated”; what cannot be estimated shows under “(no category)”. The more you assign, the more exact it gets – it is not required, not even for a limited company with many bookings. Kontor enters nothing in MoneyMoney for this.

A category counts on **every account**, on an offline account too (receivable, loan, tangible asset). If you book something out there with a category – say the part of a rent deposit the landlord keeps for damage: −100 € in the rent deposit account under “Wohnungsausstattung” –, the amount shows in its position, and the account counts as repaid by it (an invoice you book as a liability counts as an expense when it is due and the debt as taken up; a tangible asset counts as sold); net worth changes by it. Without a category such a booking is a change in value of the account, with “Zinsen” in the text or an interest category it is interest. Not counted by their category are the counter-booking of a transfer between your accounts (the movement counts once, as a transfer), Kontor's own bookings and categories that need a payment (Saving & investing, Repayment, Contributions & withdrawals, Leave out) – on an offline account they stay a change in value.

![Cash flow](img/en/cash_flow.png)

<a id="cash-flow-charts"></a>
### Charts

Below the table, charts show the same figures for a period you choose above them: on the left from–to (a click on a month opens a small calendar of the year; ‹ and › move the period by a month, as do two fingers sideways over the chart “Monthly cash flow”; a click on a month heading of the table sets the 12 months up to it, and marks that heading), on the right the last twelve months (default), the current year (its completed months) and the two years before. By default it ends at the last completed month – a month just begun would look too cheap next to whole ones. You can go on into the current month and the plan, though: those months are hatched in the charts as in the table, plan months count with their planned figures. Colour stands for the activity – surplus, investing, financing – as at the table's sections; income and inflows are green, expenses and outflows red:

- <a id="cash-flow-bridge"></a>**Cash bridge** – from the cash at the start to the cash at the end: each bar starts where the one before ended (inflows green, outflows red). For each activity (surplus, investing, financing) a bracket in its colour spans its parts – it is no step of its own but their sum. A click on a row with ▸ splits it further (positions, categories) and turns it into a bracket itself, ▾ folds it back into one bar; beside it the amount and the change against the year before – green or red only for income and expenses (more income, less expenses: green); for investing, financing, interest and changes in value without a colour, since it cannot be said whether more or less is better. From 1,000% on it is shortened (“+2k%”). At the top an amount axis: drag across the chart to enlarge that range; “Whole bridge” beside it or a click on the axis shows everything again. Opening and closing cash are the cash of the balance sheet (the sum of your liquid accounts at the end of the month): a click on them – or on a figure in the table rows “Cash at start/end” – shows it in the balance sheet, the cell lights up briefly; in the net worth bridge the same for net worth. The names keep their width when you open something; long names of parts are shortened and shown in full on hover.
- <a id="cash-flow-months"></a>**Monthly cash flow** – income and other inflows up, expenses and other outflows down, stacked by kind; below, set slightly apart and on a scale of its own, the change in net worth, split as at the bottom of the table – change in cash, reallocations, changes in value, in the same quiet colours as the dots there. In both parts a short dashed stroke marks the month's result (above the change in cash, below the change in net worth); close to the zero line it is left out. The first and the last month are always labelled. When single months are far larger than the rest (a property bought, say), the scale follows the rest; those bars are cut, marked with two strokes and labelled with their height. Dragging or scrolling up or down on the scale at the left (upper and lower part) zooms it in or out – the scale is marked then, a click on it sets it back; what no longer fits is cut the same way. With more than three years per year.
- <a id="cash-flow-wealth"></a>**Net worth bridge** – below the cash bridge: from the net worth at the start to that at the end, built like the cash bridge but only with what changes net worth – surplus (income, expenses), investment income (investing in the cash flow, but it increases net worth), interest (financing in the cash flow, but it reduces net worth), contributions and withdrawals, changes in value per account (portfolios, real estate, equity stakes). Investing and repaying are left out: they only move money between your accounts. If the balance sheet shows more than these rows explain (an unknown balance, say), the difference stands as a step of its own, “Balance check”.
- <a id="cash-flow-total"></a>**Total cash flow** (a Sankey diagram of the sources and uses of funds) – on the left everything that came in (income, loans, sales, taken from cash), on the right what it was used for (expenses, investments, repayment, interest, added to cash); each band as wide as its amount, both sides add up to the same total (above the middle, the period and its length small above it – where room is short, only the length). It is as tall as the chart beside it. Money carries no label, so all bands meet narrowly in the middle instead of tying an income to an expense; their colours blend there. Wide bands carry their share. Flows under 3% stand together under “Others”; a click on a name with ▸ opens its parts (categories, accounts), a click on ▾ or on one of the parts (band or name) closes them again; a click beside the bands (also on the total or the period) opens all parts; with something already open it closes everything. Hovering a band or name fades the others, and above the chart stand the exact amount (bold), share, period before, change and the parts.
- <a id="cash-flow-ring"></a>**Expenses compared with the year before** – expenses by position as a ring (switchable to income, then in green), the darker the larger the share; where there is room, it stands small in the slice; the period before is the same months a year earlier (for more than twelve months, further back accordingly); in the middle the total and its change, small above it the length of the period (e.g. “1 year”), beside it each position's amount and change (without a period before it is called “What expenses are made of”). Hovering the middle names both periods and amounts; hovering a slice shows its categories in an outer ring. A click keeps the slice open and labels its categories – a click on one of them shows its transactions; a second click on the slice, a click beside it or Esc goes back. A change of ±0% means the same amount, from 1,000% on it is shortened (“+10k%” = about 10,000%); in the tooltip only the amount is bold; “Others” show a change only where each of them has a period before. A position that on balance goes the opposite way in the period (more refunds than expenses, say) is no slice; the total in the middle includes it, its tooltip names it as “Offsetting items (not in the ring)”.
- <a id="cash-flow-heatmap"></a>**Expenses by month** (a heatmap) – in one card with the ring and switched to income with it (the switch is at the right): one strip per position, the darker, the more that month – at most ten, the largest of the period (“no category” always last); smaller ones are not shown on their own but count in “All expenses”. Every position is on one scale, so a large one stands out against a small one; annual payments stand out. Single huge months do not fade the rest: the scale follows the usual months – the highest of them has the strongest colour. Outliers above it have it too, plus a frame and their amount (rounded) in the cell – ▲, ▲▲ or ▲▲▲ if the cell is too narrow, the more the further above; the tooltip gives it exactly. Below, a row with all of them together (“All expenses”) on a scale of its own. On the right the average per month (more than two years: cells by quarter); hovering a cell shows the same month a year before with the change and, below a line, which categories made up that month, a click the transactions (in the side panel; a click on a name shows those of the whole period; from there under “Transactions & receipts”, the filter is shown at the top and can be cleared; estimated uncategorised ones are not included). A click in the “All expenses” row shows all of that month's transactions in this direction – all categories as one filter, plus those without a category (except payments between your areas). At the top right you switch from **Amounts** (default) to **± year before**: each cell then shows the change against the same month a year before – green better, red worse, the stronger, the more; ±0% grey. The scale ends at 100% at most, so that usual changes of a few percent can still be told apart; what lies above has the strongest colour, a frame and its change in the cell (from 100% whole percent, from 1,000% shortened, e.g. “+1k%”) – or ▲ to ▲▲▲ (▼ for a decrease) if the cell is too narrow. With nothing the year before there is a ✦ for “new” in the strongest colour, without a frame. An empty frame means: the year before is not known. On the right then the change of the whole period. The tooltip stays the same (amount and year before).

Hovering a column or bar shows the exact amounts; the current month and plan months are hatched, in the bridges the bars as soon as the period contains them. You change the order of the charts with ↑ ↓ beside the title (on hover); “Reset view” above the charts brings back the default: cash bridge and monthly cash flow, below them net worth bridge and total cash flow, last the comparison with the year before and expenses by month.

![Cash flow charts](img/en/cash_flow_charts.png)

<a id="report"></a>
### Monthly and yearly report

**Report** above balance sheet and cash flow makes a PDF of one or two pages (in German) from an area's figures for a closed month or year – several areas at once, with only the content you choose –, looked at first, then kept in the receipt folder under *Export/Dokumente*.

<a id="categories"></a>
## Categorise

**MoneyMoney is the only truth.** Kontor has no categories of its own: it shows MoneyMoney's and helps fill the gaps. Subcategories follow their parent after “›” (Wohnen › Miete); a “/” is part of a name.

| In MoneyMoney | In Kontor |
|---|---|
| create and rename categories | assign what has no category yet – Kontor enters it in MoneyMoney |
| fixed rules (settings of the category → rules) | [rules of your own](#categories-rules) you confirm once – or proposals to paste there |
| | decide which cash flow position a category counts in ([Cash flow positions](#categories-positions), linked at the top right of the page) |

The page has four tabs: **Open** (what has no category yet), **Unusual** (categories that do not fit Kontor's suggestions), **Rules** (by which Kontor assigns by itself) and **Entered** (what Kontor entered in MoneyMoney).

**Open** shows all transactions of your bank accounts without a category in MoneyMoney – only the areas you tick at the top (at first the private ones; leave out a company with very many bookings, say, Kontor keeps estimating its positions in the cash flow) –, grouped by counterparty (loans, equity stakes and other accounts count by their position, not their category).

The **Period** beside it sets which transactions appear here and count as open – also the number next to “Categorise” in the sidebar and in the overview: at first the current year (on 1 January it moves on to the new one by itself). The buttons fill From and To: the current year or the year before, each from 1 January to 31 December – a year chosen this way stays after the turn of the year too, then you switch –, or “All”; you can also choose both days yourself, an empty field means: no limit. Your choice – areas and period – is kept until you change it. So you need not categorise older years after the fact. Balance sheet, net worth and the totals in the cash flow are right without categories too – Kontor keeps estimating the positions of such transactions; only the breakdown of those years is less exact, and in the first categorised year the comparison with the year before compares with estimates.

Transfers between accounts of the same area are not in the list – not even when the counter-booking was entered by hand in an offline account: they are never income or expense. Payments between two of your areas are in it until they have a category: assign salary or rent, give a contribution or withdrawal your transfer category. The bar above shows how far you are: how many of these transactions are categorised for certain (a category from MoneyMoney or assigned here) and what share of the amount – the cash flow estimates the rest; it applies to the filters chosen.

Every counterparty has a suggestion as soon as Kontor has a clue, coloured by how likely it is right ([Suggestions](#categories-suggestions)); Kontor never applies it by itself. “Assign” enters the category in MoneyMoney, “Accept likely ones” all green ones at once. Under “Transactions” you deselect single ones – for example for a shop where you buy different things. You choose only from categories that exist in MoneyMoney – create a new one there. Single transactions can also be assigned under Transactions & receipts (click a row or select several); there you can also change a category from MoneyMoney (after asking). In cash flow, “Assign” next to “(no category)” leads straight here.

![Categorise](img/en/assign_categories.png)

If you rearrange things in MoneyMoney – a category renamed, moved or deleted, transactions dragged into another category – Kontor reads all transactions again at the next sync; your cash flow position stays with the category.

What you assign from an added iPhone, Kontor on the Mac enters at once, as there ([with Face ID](#iphone-devices)). What waits for the next sync (MoneyMoney locked) counts already (⏳ in the transaction list). MoneyMoney's default category “Uncategorised” counts as no category.

<a id="categories-suggestions"></a>
### Suggestions and how likely they are right

For every open transaction Kontor looks for the likeliest category and estimates how often such a suggestion is right – from what happened before: if k of n comparable transactions had this category, it is right about (k + 1) / (n + 2) of the time (1 of 1: 67%, 3 of 3: 80%, 9 of 10: 83%). The colour shows it: **green likely** (from 80%), **yellow possible** (from 60%), **red unsure** (below, down to a guess). Point at the suggestion and the reasons are there. At the top you filter by colour – say, look at the unsure ones first and then take the sure ones with one click.

What Kontor goes by, the strongest first:

- **The same counterparty** (IBAN, otherwise name): which categories its transactions so far have, in the same direction (expense or income). If its transactions are split, those like this one count – with exactly this amount, on the same side of an amount limit (utilities below, rent above 500 €) or with the same word in the purpose; the rest of its history then counts as much as one more transaction. This way twenty rents do not turn a utility statement into rent.
- **Counter-booking**: if the same amount with the opposite sign stands within five days on another of your accounts (bank account or offline account, same currency, without a category or as a transfer), or if the other account is yours, Kontor suggests your transfer category – not when one of the bookings names someone else's account or the two name different names.
- **Words of other counterparties**: a word from name or purpose that other counterparties had with a category (“Versicherung”) – counted per counterparty, not per transaction, and weighted a little less than its own history.
- **Meaning**: with the [AI assistant](#assistant) switched on, the right “Read your figures and transactions” and the model for search by meaning, Kontor also compares how alike the texts are (one streaming service resembles another, even without a word in common) – with the comparison values the assistant creates on this Mac anyway; nothing new is created for it, nothing goes out.
- **Name of a category**: if a word of the transaction is in the name of one of your categories (“Strom” in “Wohnen › Strom und Gas”), only a clue.
- If none of this is known, your most common category for expenses or income stands there – red, marked as a guess.

Even a green suggestion is an estimate from your work so far, no promise – Kontor can be wrong. If two ways point to the same category, the suggestion becomes more likely; if another points to a different one, less sure (“Also points to …”). Only categories that exist in MoneyMoney are suggested. **Accept likely ones** enters only green suggestions; in the filter **Possible** the button is called “Accept possible ones” and takes yellow ones too – never unsure ones, you assign those one by one. What you assign goes into the next suggestions at once.

<a id="categories-doubts"></a>
### Unusual: when a category does not fit

Here you find wrong categories: coarse outliers where the category does not fit – say, one “Restaurant” among twenty transactions “Lebensmittel” at the same shop. For this, Kontor looks at every transaction as if it had no category yet: if it would then suggest another category at least 60% likely ([how sure](#categories-suggestions); if the counterparty has no history yet, at least 80%), and everything comparable gives the one set less than 10%, it stands here. What Kontor gives some chance does not show here: if it suggests A at 60% and knows it can be B at 30%, B is fine – a category C that nothing points to is not. Nor when the category's name fits the transaction or a transfer has its counter-booking.

Per counterparty, **your category** stands beside **Kontor's suggestion** (point at it: the reasons). Each button names the category that holds afterwards: **Accept “Suggestion”** enters Kontor's suggestion in MoneyMoney – as everywhere, Kontor replaces your category only after asking; **Keep “Yours”** changes nothing in MoneyMoney and takes the transactions off the list as long as they have this category; **Other…** opens a field for a third category. Kontor changes nothing by itself.

<a id="categories-payments"></a>
### Payments out of the ordinary

**Categorise → Unusual** starts with payments worth a look: a regular amount that went up, something paid twice, a regular income that did not come, a payment far higher than ever before; **All right** takes one off the list.

<a id="categories-rules"></a>
### Rules

Confirm a proposed rule once with **Enter automatically** and Kontor enters the category by itself from now on – only where there is none, switched off or undone at any time. Or add the rule in MoneyMoney instead: if you assign a counterparty several times in Kontor, MoneyMoney evidently has no rule for it. Kontor proposes one under Categorise → Rules – in MoneyMoney's syntax, for example `name:"Baumarkt*"` or `remote_account:"DE…" AND purpose:"miete"`. If the same counterparty also has other categories, Kontor adds words of the purpose or the direction of the payment; it proposes only what matches no transaction of another category. Copy the expression, paste it in MoneyMoney into the settings of the category under rules and choose to apply it only to uncategorised transactions – then “Done”.

<a id="categories-write-back"></a>
### Entering in MoneyMoney and taking back

There is no switch for it: your click on “Assign” is the release – Kontor enters only what you assign yourself or a [rule](#categories-rules) you confirmed says. Safeguards:

- Kontor sets only the category field of a transaction; amounts, dates and deleting are not possible this way.
- Right before writing, Kontor reads the transaction again from MoneyMoney and writes only if it is unchanged and has no category yet (or the one Kontor set).
- An existing other category is replaced only after asking; otherwise it stays.
- Kontor never creates or changes categories or rules in MoneyMoney.

**Entered** lists every category Kontor entered – newest first, with the transaction, the category before and the one entered. Pick one or several and **undo them** (undoing what was entered; on the Mac or from an added iPhone with Face ID, after asking): MoneyMoney gets back the category that was there before Kontor (none: “Uncategorised”) – also when Kontor changed the same transaction several times. For this, Kontor again reads the transaction right before; if MoneyMoney now shows another category (changed by you), it stays, and the row is faded and marked. Transactions outside what Kontor reads cannot be taken back here.

<a id="categories-conflicts"></a>
### Conflicts with MoneyMoney

If you assign while MoneyMoney cannot be reached (locked, quit), your assignment waits and Kontor enters it at the next sync on the Mac. If you have meanwhile categorised the transaction yourself in MoneyMoney:

- **the same as in Kontor** – nothing to do, the assignment is done;
- **categorised differently** – Kontor does not decide itself and enters nothing. The transaction appears under **Categorise → Conflicts** (the tab appears only then; the overview names conflicts under To do) with both categories. Pick one or several: **Keep MoneyMoney's** leaves the category there, **Enter mine** replaces it with yours (after asking). For this, Kontor reads the transaction again right before and replaces only exactly the category shown – if you have categorised it differently in MoneyMoney once more, it is back with the new category.

If you assign a transaction with a conflict anew, the new assignment counts. What the assistant assigned on its card, Kontor enters only where MoneyMoney shows no category – one you set there counts, without a conflict. If you assign while MoneyMoney is running (on the Mac or from an added iPhone), Kontor asks at once (as under [Entering in MoneyMoney](#categories-write-back)).

Kontor enters a waiting assignment only as long as the transaction is still the same (account, date, amount, name) and the category still exists in MoneyMoney – if you renamed or moved it there, Kontor follows it. Otherwise it drops the assignment instead of entering it somewhere else, and names it after the sync under **Auto bookings → Notes** and at the top of **Categorise** – until you have opened Categorise on the Mac or on an iPhone that may change things (after that the note disappears by itself; a device that only views leaves it); then assign the transaction anew. If MoneyMoney does not answer in time while a category is being entered (because a dialog is open there, say) and enters the category later after all, Kontor finds it as soon as it reads MoneyMoney the next time, and lists it under **Entered** – also for taking back.

<a id="categories-positions"></a>
### Cash flow positions

The cash flow has a fixed outline; your MoneyMoney categories count in it. Accounts & rules → Cash flow positions is this mapping: on the left every MoneyMoney category with transactions and the sum of the last twelve months, on the right its position in the cash flow:

- **Automatic** – like the category above it, otherwise Kontor's proposal from the name (such as “Einkommen › Rückzahlung Finanzamt” → Refunds, “Sparen” → Saving & investing).
- A position you choose also counts for all categories below it that have none of their own.
- **Saving & investing** is no expense; under **Target account** next to it you choose the account the money goes into (for this position only, and needed only where it says “missing – please choose”; more precisely per recipient, see below). **Transfer** – money between your accounts or areas, neither income nor expense – looks for the counter-booking. **Contributions & withdrawals** – money from and to partners outside your areas – counts under financing in a company, under equity stakes privately. **Leave out** takes the category out altogether: its amount counts in no row and shows as a difference in the check against the balance sheet (with this reason) – only for exceptions such as a wrong booking that is reversed later.
- A property's categories (Real estate → Rental category) have rows of their own in the cash flow, “Rent” and “Costs”. On the property's category itself the sign of each booking decides, a subcategory counts by its total – so a refund under “Kosten” lowers the costs instead of counting as rent.

**mixed?** next to a category: single payments in it are far larger than the rest (at least 5,000 € and ten times the usual ones) – such as purchase price and loan payout in a property's category beside the rent. In the cash flow everything in a category counts in its position; the purchase would thus count as costs, the payout as rent. A click on the hint shows the payments; if they do not belong there, give them a category of their own in MoneyMoney (say, under Sparen & Anlegen or Darlehen). If they do belong (a large repair), click **Belongs here** – then Kontor no longer reports them. Checked is what counts as income or expense, in areas you do not categorise only a property's categories; the overview names them under To do too.

Planning plans every position and the categories in it; a MoneyMoney budget counts for its category. Nothing changes in MoneyMoney. The column headers stay in place as you scroll.

<a id="categories-tree"></a>
### Recommended categories

Above the table stand the recommended categories for MoneyMoney – folded, open them when needed; for orientation only: what you do not need (such as Umsatzerlöse without a business) you do not create, and on the right each row shows which of your categories counts there. Every row with ✓ or ○ is a category; indented rows you create as a subcategory of the row above, because they count in another position (Darlehen › Tilgung and Zinsen). In grey after “›” are only examples of finer subcategories – not required. At the top you switch between **Private** and **Business**: each side shows only its rows with their names (such as “Wohnen” private, “Raumkosten” business). The basic rule: **one category per purpose**. What belongs in different positions never belongs in the same category – a category “Immobilie” holding purchase price, costs, loan rate, loan payout and rent, say, turns the payout into rental income and the purchase price into costs. Better:

| Category in MoneyMoney | Position |
|---|---|
| Gehalt, Kapitalerträge, Wohnen › Miete …, Lebenshaltung › …, Mobilität, Versicherungen … | the one of the same name each |
| Minijob, Bonus, Tantieme, Nebeneinkünfte from your own work (fees, book sales) | Earned income |
| Gewinnausschüttung, Gewinnanteil – from any company, your own GmbH or partnership too | Investment income – also with your own (see below) |
| Entnahme, Einlage – capital you take out or pay in | Contributions & withdrawals; between your areas Kontor finds them even without a category |
| Verkäufe – used things sold (classifieds, eBay) | Other income – “Verkauf” in a company: Revenue |
| Rente, Pension, Kindergeld, Elterngeld | Pensions & benefits (company: Grants & subsidies) |
| Taschengeld, Unterhalt, Erbschaft – received | Support & gifts (no earned income: nothing given in return) |
| Taschengeld, Unterhalt, Geschenke, Spenden – given | Support, gifts & donations |
| Auslagen – what you pay for others and get back (such as fuel for your company): payment and refund in the same category | Reimbursable expenses – cancels out, until the refund the amount stands open there; the company books the refund with its costs (such as Transport) |
| Lebensmittel, Restaurant, Friseur, Drogerie, Haustier, Einrichtung, Haushaltsgeräte | Living (food and drink always here, at home or eating out; furnishings are not Housing – that is rent and utilities) |
| Kita, Schule, Studium, Weiterbildung | Education & childcare (company: Training) |
| Haftpflicht, Kranken-, Unfallversicherung | Insurance – a refunded premium stays in its category and lowers the premium |
| Private Rentenversicherung or Kapitallebensversicherung, Riester, Rürup | Saving & investing – builds up assets, covers no risk |
| Sparen & Anlegen – only for money to investments without transactions in MoneyMoney (portfolio: buying securities, the sale back to the account in the same category; pension plan, building savings); one category is enough | Saving & investing, target account beside it or per recipient |
| Darlehen › Tilgung and Darlehen › Zinsen – two categories, only for loans without an account in MoneyMoney | Repayment and Interest respectively |
| Kaution – received from the tenant (best as an account of its own, see [Setting up a property](#setup-property)) or paid as a tenant | received: Loans taken up and Repayment; paid: Saving & investing – never rent or Housing |
| Company: Umsatzerlöse, Wareneinkauf, Personal, Raumkosten, Betriebskosten, Umsatzsteuer | the one of the same name each (Raumkosten: Housing) |
| Company: Gesellschafter › Einlagen, Ausschüttungen – partners outside your areas | Contributions & withdrawals |
| Immobilie ‹name› – one per rented property; subcategories such as Miete and Kosten as you like, recommended where there are refunds (service-charge or utility statement) | the property's rows (Real estate → Rental category): rent under income, costs under expenses |
| Purchase of an investment – property, company shares… – including costs (notary, land transfer tax, agent); as a subcategory of the property choose the position yourself | Saving & investing, target account: the account of the property or equity stake |
| Umbuchung | Transfer – between your accounts and areas, also contributions and withdrawals |

Only rented properties have a group of their own (**Rental**): their rent and costs run through your own accounts, mixed with everything else – hence one category per property, so that Kontor assigns them to it. A company has accounts of its own (in Kontor an area of its own); from it only distributions (investment income) or withdrawals reach you. Purchase and loan work for a property as for any other investment (table above).

Investing and financing are best set up through accounts: every investment (portfolio, fixed deposit, pension plan as an offline account) and every loan as an account of its own in MoneyMoney. Kontor then finds savings by their counter-booking, splits investing by the kind of account (securities, real estate, equity stakes…) and shows loans taken up, repayment and interest per loan – with no category at all. That is why there are no further positions for them; the categories above are only for money whose destination is no account with transactions in MoneyMoney. A loan payout counts as a loan taken up – apart from repayment – through a loan account or under a repayment category.

The card is one category tree for all areas – private, sole trader, partnership, company: Kontor tells the area by the account, the category only gives the purpose. Same purpose, same category, also across areas; where a name means different things depending on the side (receiving or paying a salary), two categories.

Kontor recognises these (German) names and proposes the position itself; a ✓ means one of your categories counts there already. You create them in MoneyMoney – Kontor creates no categories.

Payments between two of your areas (a contribution to your partnership, say) count as a contribution or withdrawal as long as their category is no income or expense – clearest with “Umbuchung”. If you also book such a payment against a capital account kept as an offline account (with you an equity stake or receivable, in the company a liability), Kontor links the payment with that counter-booking: the net worth stays, no change in value arises. If the account does not visibly belong to the other area (its name, an account mirror, the stake) and the booking fits another payment without an IBAN just as well, it stays as it is – the payment then counts as a plain contribution or withdrawal.

A profit distribution from your company counts as investment income like any other (by category or purpose). At the same time the value of your stake falls, as a share's price falls after its dividend – the stake's booking rule books this change in value.

![Cash flow positions](img/en/category_positions.png)

<a id="positions-recipients"></a>
### Target account by recipient

When you transfer to an account of your own in MoneyMoney, Kontor finds the counter-booking itself. Not so for money that arrives as a booking on none of your accounts, such as a portfolio or a pension plan kept by their balances only. For those, all recipients of such payments – under “Saving & investing”, recognised as a reallocation or as a “Transfer” without a counter-booking – are listed below the table with category, count and sum. Kontor chooses the **target account** in this order: your choice per recipient, otherwise the category's target account (also for its subcategories), otherwise the area's only portfolio. Where “automatic” shows the right account, nothing is to do; recipients without a target account are marked. Per recipient you choose:

- **Automatic** – as just described; the result stands in the menu.
- **An account** – applies to every payment to this recipient, whatever its category; this comes before the category's target account. This way one category such as “Sparen” can go into several accounts (say, a portfolio at one bank, another at a second).
- **No account in MoneyMoney** – the money leaves the net worth Kontor sees.

**Money to an account that has balances only** – buying and selling securities, a term investment, a P2P account: such accounts have no transactions in MoneyMoney, so the booking on the current account lacks its counter-booking. In substance it is a reallocation: no expense, the net worth stays. Kontor counts it as an investment in the account (purchase −, sale or payout +); as the account's change in value there then remains only what prices or interest brought. This is how it gets there, in this order:

1. **A category with the position Saving & investing** (such as “Sparen › Depot”) – the safe way; purchase and sale in the same category, the target account stands beside it or per recipient.
2. **Without a category or with “Transfer”** Kontor recognises it itself if the booking says so: a securities trade (buying or selling securities, savings plan, fund purchase, purchase or sale with an ISIN, portfolio transfer) goes into the portfolio, a fixed deposit into the account for term investments; the account's IBAN is enough as well. Among several accounts the one at the bank the booking names counts (without an IBAN: at the current account's bank), otherwise the one whose name it names, otherwise the only one of its kind. This is an estimate: it stands in the table below (category “no category, estimated” or “Umbuchung”), and there you change the account – “No account in MoneyMoney” takes it back (the booking then counts as an expense or income again).
3. **A “Transfer” that lacks its counter-booking and says nothing more** – to a P2P account, say –, stands in the cash flow under “Unclear” and in the table below with “Please choose”: choose the account once (or “No account in MoneyMoney”), then every such transfer to this recipient counts there.

Kontor would rather recognise too little than wrongly. A portfolio's income and costs are no reallocation (dividends and interest to the current account are investment income, portfolio fee and Vorabpauschale are expenses), nor are contracts with a purpose of their own (building savings, Riester). From a recipient's earlier categories Kontor does not conclude saving – a broker's invoice stays “no category”; your choice per recipient, too, applies without a category only to bookings that themselves name a reallocation.

Where it is clear, Kontor proposes a portfolio (the same bank as the recipient's IBAN, or a word shared in the name); it counts only once you apply it and save. Money without a target account does not count as price gain: in the cash flow it stands under changes in value as a row of its own, **Investment without target account**, which offsets the portfolio's rise, with a link here – so the net worth is right even without a target account, only payments and growth are not told apart. An account that no longer belongs to the area is named under Setup; then the automatic choice applies again.

<a id="planning"></a>
## Planning

With planning you plan the future: a forecast for wealth and liquidity. It continues the past – by rules on three levels: the **area's default** (one rule for income, one for expenses, under Parameters), the **position** and the **category** in it. The deepest level that sets something counts – method and increase each on its own. A position with categories is the sum of its categories; each category follows the position until it gets a rule of its own (level “Details”). On the iPhone a row's rule stands behind the tag of its method – a tap on it shows the fields.

- **Method**: Ø of the last 12 or 6 completed months, same month last year, fixed amount per month, annual amount (÷ 12), MoneyMoney budget (without a budget: Ø 12 months), none. A fixed amount or a budget of the position is shared by its categories by their share of the last 12 months (refunds get none of it). For expenses a fixed amount or an annual amount always counts as an outflow, whatever sign you enter it with (like a budget); for investing and financing your sign applies. The same month last year is never the current month (it is not complete yet): then the same month a year earlier counts, with the increase of two years; if there is none, the Ø of the completed months.
- **Increase**: default (income: “Income increase”, expenses: “Expense increase” or else the inflation), none or own % p.a. (from −100 to 1000).
- **Planning model**: Average, Conservative, Same as last year or Budget sets the area's default with one click (what each does is in its tooltip).
- **Own values**: double-click a plan cell, a category's too; ↩ takes it, Esc or a click beside it without a change leaves the suggestion as it is. The rule goes on for the other months, ↺ brings back the suggestion. An own value of a position is shared by its categories without a value of their own.
- **Asked first**: when you change a rule with values or rules of your own beneath it, Kontor lists them with the new value – **Keep** or **Replace**. Without your choice nothing is replaced; the same goes for the assistant's proposals.
- **Traceable**: every plan cell shows on hover how it comes about – base, increase, result and where the rule comes from; a right click gives the assistant the same.
- **Key figures** over the next 12 plan months: savings rate (surplus ÷ income), runway (cash ÷ planned fall per month), interest burden (loan interest ÷ income).

![Planning](img/en/planning.png)

- **Loans**: interest on the projected remaining balance, repayment = instalment − interest.
- **Performance** per account in % p.a.; equity stakes optionally linked to the planned net worth of the company (share × net worth).
- **Events**: one-off or recurring reallocations, income and expenses – e.g. repaying a loan in one go from the portfolio.
- **Real estate**: active calculations contribute rent, costs, interest, repayment, remaining debt and property value. If the instalment of one of their loans runs through a category (such as “Zinsen”), Kontor plans it there and not once more from the calculation – but only where it is clear whose instalment the category holds. Otherwise (with several loans paid out in different months, say) the instalment comes from the calculation and can stand twice – never without a note under the loan schedule that says what to do: if the row “By category” holds the instalment, change its rule (to “None”, say). A loan that is repaid gets no more instalments from its calculation.
- The plan always runs to December; “Inflation-adjusted” shows plan values in today's purchasing power – own values you enter with the switch off (as the amount of their month).
- The projected balance sheet per position and account is in the plan columns under Balance sheet (with “Plan”) and in the Excel export. The plan applies per area.
- If an area's settings cannot be calculated with for once, the figures show Kontor's default; a red line at the top says so and names what cannot be read (under the notes of the overview too) – balance sheet and cash flow stay. Your settings still stand there as saved, your own monthly values under the red line: correct or delete there what is not right. Deleting always works; any other change Kontor takes again only once the entry named is in order. “Reset plan” (under Parameters) clears everything.

<a id="investments"></a>
## Investments

Every investment – each property and each equity stake – with the same account: what you paid in, what came back and what it is worth today.

<a id="investments-setup"></a>
### Setting up investments: new accounts and loans from MoneyMoney

Kontor takes what MoneyMoney already says (area, position, a participation as an investment); its setup on each investment's page names what is missing or gone with Kontor's proposals, and accounts that belong to no investment (a property's value, a loan) stand below the list to take over, assign or hide.

<a id="properties"></a>
## Real estate

Calculate a rental property (flat, house) and see its return: any number of calculations (scenarios) per property, one of them active. Inputs:

- Purchase price and transfer date; ancillary costs (real estate transfer tax, notary, land registry, broker; immediately deductible items separate); building share and depreciation rate or remaining useful life.
- Net cold rent and service charges, vacancy, rent adjustment (index rent by CPI with pass-through factor and threshold, fixed rate or none); non-recoverable costs and reserve (with CPI or fixed rate).
- Loans: annuity, repayment loan or bullet; settled monthly like banks or annually on the 1 January balance like vendor loans; special repayments recurring or single, fixed-rate period with follow-up rate, maturity with repayment.
- Shareholders with share and tax rate, distribution, value development, sale year.

Kontor rejects invalid inputs with the field name.

![Real estate](img/en/property.png)

Result: monthly and annual table (rent, costs, interest, repayment, depreciation, taxable result, tax, cash flow, wealth accumulation, remaining debt, property value), key figures (purchase price factor, gross and net rental yield, cash-on-cash, DSCR, LTV, IRR until sale) and notes (open maturities, missing follow-up rate, negative cumulative cash flow).

Links to MoneyMoney: rental category and loan accounts for the plan/actual comparison per year, property account for the value in the balance sheet. Without a rental category Kontor itself takes the category under Vermietung, Immobilien or Objekt carrying a word of the property's name – say “Vermietung › Parkweg” for “Parkweg 12”; a house number must agree, a category fitting several properties counts for none. Without a fitting category, rent and property costs, recognised by words like “Miete” or “Hausgeld”, count as estimates for the property that name or purpose name, else for the area's only one – not while you book rent under a category of its own without a property.

“Add to plan” feeds the plan of the area; the depreciation of the active calculation goes into the tax overview as long as no annual value has been entered there by hand. Excel export per calculation. Documents (purchase contract, appraisal…) are stored as links – the files stay where they are. Simplified: tax per shareholder = share × result × tax rate (no progression, no loss offset), straight-line depreciation.

<a id="properties-account"></a>
### Statement of a property: result by year, plan against actual

The tab **Statement** shows for each year what a property brought and is planned to bring – booked, the running year with the rest of its plan, then the active calculation – and plan against actual.

<a id="properties-depreciation"></a>
### Depreciation

The tab **Depreciation** on a property's page keeps its asset register from the bookings of its branch – land never written off, the building by its rate from the transfer to the sale, inventory and low-value assets, acquisition-related repairs moved in only by your click; each booking's kind changeable and splittable in Kontor, MoneyMoney unchanged – and the tax overview takes its depreciation from there.

<a id="properties-leases"></a>
### Leases

Under **Tenants** on a property's page: its leases with the rent of each month, what was due and what came in, arrears, and when an index clause, a graduated rent or a fixed raise lets the rent change – entered only by your click.

<a id="properties-invoice"></a>
### Standing invoice

From a lease Kontor writes the standing invoice a rent with VAT needs as a PDF – numbered per area, with the area's letterhead of the day, kept in the receipt folder and linked to the property; a new one when the rent changes, naming the one it replaces.

<a id="properties-charges"></a>
### Service charge statement

The tab **Service charges** on a property's page splits a year's operating costs – from its categories and entered by hand – among its tenants by area, units, persons, consumption or directly, deducts the advances paid and makes the statement as a PDF, with the deadline under Open.

<a id="properties-index-letter"></a>
### Rent change by index

For a rent stage set by the index Kontor writes the letter to the tenant as a PDF – the index before and now, the change, the calculation to the cent, the new rent and from when (§ 557b BGB) –, kept in the receipt folder and linked to the property.

<a id="properties-reminder"></a>
### Payment reminder and formal reminder

When a rent is missing Kontor writes the letter to the tenant as a PDF – first the payment reminder, once its date has passed the formal reminder –, offered only when the bank was asked recently and payments that might match were looked at; interest and costs only if you choose them, and Kontor sends nothing.

<a id="tax"></a>
## Tax

The figures for the tax return (income and income-related expenses per property, interest on debt, depreciation) – per area (main area = private, each company with your share) and year: rental income per property from the categories `Vermietung › Property › Type` (any number of properties, private ones too), interest on debt per loan (interest and fee bookings in the loan account; mapping loan → property under Accounts & rules → Tax), depreciation, tax positions from category names (adjustable under Accounts & rules → Tax) and transactions without category as items to check. A property's depreciation you enter per year in its column (empty: the depreciation from its calculation under Real estate); it saves itself as soon as you leave the field, and the figures follow at once. Purchase price, costs of purchase and deposit under the rental category count neither as income nor as an expense (the purchase is written off through depreciation, a deposit you owe back) – they stand as a group of their own with the tax positions. A year's receipts can be exported as a ZIP with an overview. No tax advice.

<a id="tax-form"></a>
### Anlage V per property

Under Tax & bookkeeping → Anlage V Kontor lists each line of the German form for rental income per property, ready to copy into ELSTER – for a partnership with each partner's share.

<a id="tax-turn"></a>
### Turn of the year (10-day rule)

A recurring payment made and due between 22 December and 10 January counts in the year it belongs to (§ 11 EStG): Kontor proposes the year, and it moves only once you choose.

<a id="tax-invoice-date"></a>
### Invoice date and receipt type

Each receipt is an invoice or a document; the invoice date is optional, Kontor suggests it from the receipt's text, and the tax page lists the invoices still without one.

<a id="tax-vat"></a>
### VAT return

For a company that opted for VAT, Kontor works out the monthly or quarterly VAT return by ELSTER's codes – to copy into ELSTER – with the day it is due and whether you filed it.

<a id="tax-vat-rent"></a>
### Accrual and cash taxation

With accrual taxation the VAT return counts the rent each lease states, month by month, and only matches the payments; rent that will never come is taken back with a click (code 50).
<a id="tax-distribution"></a>
### Distributions and withdrawals of the partners

For a partnership that only lets property, Kontor works out each partner's tax on the own share of the result and proposes what the account can pay out for it, less what was already withdrawn; for a corporation, what it can distribute of its profit and the tax it withholds.

<a id="tax-package"></a>
### Package for the tax advisor

Under Tax & bookkeeping → Tax advisor you choose an area's transactions of a tax year and their invoices and documents; Kontor puts them into a ZIP in your receipts folder – an Excel overview and the files, numbered by transaction.

<a id="accounting"></a>
## Bookkeeping

Under **Tax & bookkeeping → Files** you load what the accountant hands out for a company – trial balance, income statement (BWA) or statement of values as CSV, Excel or PDF –; Kontor reads it on your Mac and keeps it encrypted.

<a id="warehouse"></a>
### Data warehouse (BigQuery)

If DATEV's figures are in your own data warehouse at Google, Kontor fetches the trial balances from there – read only, off until you set it up under Settings → Data warehouse, out of one view named `kontor_salden`; its columns, an example and the two roles the service account needs are in the German help for now.

<a id="accounting-check"></a>
### Checking what was read

What Kontor did not read for certain counts nowhere and waits under **To check** until you enter, confirm or leave it out; debit and credit, and every sum the file prints, are checked.

<a id="accounting-statement"></a>
### Balance sheet and P&L

Out of the trial balance Kontor makes the balance sheet and the income statement, each account under its item by the standard chart of accounts (SKR03 or SKR04) or as you say; what does not add up is named with its amount.

<a id="accounting-figures"></a>
### Key figures

Revenue, gross profit, EBITDA, liquidity, working capital and net debt of a company beside last year's, each with its derivation and the files it comes from; what the files do not say is “–”, never extrapolated.

<a id="accounting-beside"></a>
### Items on no bank account

Stock, receivables, liabilities, provisions and retained earnings from a company’s newest trial balance stand below its balance sheet and on its overview, with their date and source; what already stands on an account in MoneyMoney is deducted, so that nothing counts twice.

<a id="accounting-items"></a>
### Open items and due dates

A company’s list of open items (customers and suppliers, as CSV, Excel or PDF) shows what is due and what is overdue on the day of the list, held against the trial balance of the same day.

<a id="receipts"></a>
## Transactions & receipts

The transaction browser shows all filters at the top at a glance, in three rows: area, year, account and search; direction, “Without receipt”, “Without category” and period (from–to); categories (with their subcategories) – after a click in the cash flow's heatmap they are already set.

Link receipts (invoices as PDF, images, e-mails, Office files) to a transaction – by choosing a file, drag & drop or a photo on the iPhone. Kontor stores them as normal files in the receipt folder (default `~/Documents/Kontor-Belege`, subfolders by a pattern, e.g. `{year}` or `{year}/{entity}`), file name `Date_Amount_Name_ID`. A file outside the folder (also in iCloud Drive) stays where it is: Kontor does not copy it but only keeps the reference to it (“Link file on the Mac”) and shows whether it is local or still downloading from iCloud. Existing files in the receipt folder can be assigned to a transaction later (links in it that point outside the folder don't count – add such files like any other file outside). Up to 60 MB per file. The index is stored encrypted in the data folder; the files remain usable without it. Deleting in Kontor never affects files outside the receipt folder. Kontor links a receipt to its transaction only on its side: MoneyMoney gets no reference to it. You can also give a receipt to the [assistant](#assistant) – it looks for the matching transaction and proposes to file it.

<a id="e-invoices"></a>
### E-invoices

Kontor reads electronic invoices (XRechnung as `.xml`, ZUGFeRD and Factur-X as a PDF with the data inside), works their sums out again, shows them as a readable invoice and keeps the file unchanged.

<a id="e-invoices-auto"></a>
### Link e-invoices by itself

Switched on once under Settings → Receipts, Kontor links each e-invoice in the receipt folder to its transaction by itself – only if its number, amount and issuer certainly fit exactly one; in Kontor only, and removable at any time.

<a id="by-hand"></a>
### Booking by hand

With **＋ Booking** above the list you enter a booking into an offline account of MoneyMoney (cash, an expense, a correction) – after a question naming all of it, only into accounts without a bank connection, exactly once; changed or deleted afterwards only in MoneyMoney.

<a id="rules"></a>
## Booking rules

Booking rules set what Kontor books automatically into your offline accounts in MoneyMoney:

- **Loans** – recognise the instalment, book it as repayment to the loan account, add the interest.
- **Equity stakes** – keep your stake account at each company's value.
- **Account mirrors** – take every booking of one account into another with the opposite sign, between any two accounts.

![Booking rules](img/en/rules.png)

Each loan is one row (name → loan account, on the right what is open); a click opens the details. Each company has its own card. Next to every field a **?** briefly explains what it does (click: this section). Next to every rule you see the **target** and the **actual** balance, and whether it is up to date or how many bookings are open – already while you edit. **“Save and check”** (⌘S) at the bottom applies to all changes on the page and checks them against MoneyMoney. If the rules changed meanwhile (by the assistant, say), Kontor saves nothing and asks you to reload the page. A rule the assistant added or changed carries the note “Not confirmed yet – bookings only after approval”: its bookings wait for your approval – also when booking fully automatically – until you accept it with **Confirm** and save.

<a id="auto-bookings"></a>
### Auto bookings

“Auto bookings” shows what the booking rules want to book and have booked, and lets you approve bookings.

**Book fully automatically** (switch at the top of “Booking rules”; on the Mac or from an added iPhone with Face ID) has two positions:

- **Off** (default): the bookings appear under “Auto bookings” and are created only once you **approve** them there (likewise on the Mac or from an added iPhone with Face ID). One by one: untick to leave a booking out, the pencil changes the text, for loans also date and amount (the mark stays), ✕ does not book it – it then shows under “Not booked”; what you only untick keeps waiting. What you leave out or change moves every later balance of the same account: Kontor recalculates the list at once (the next value adjustment makes up for it, for loans the interest after it – tagged “adjusted”, “new” or “not needed”; interest after a repayment you unticked waits with it: “waits”) and books exactly the amounts shown – if something changed in MoneyMoney meanwhile, it books nothing and shows the new ones. After a rule is saved, Kontor works the list out anew at once.
- **On**: at every sync Kontor itself books what is **new since the last check**: a new payment, a month that ended, a new value of the company, a new booking in an account mirror. Older ones wait for your approval even then (note “older”) – bookings into the past (e.g. when setting up with an earlier “Book from”) and ones missing again because you deleted them in MoneyMoney, and the interest building on them.

The top right of “Auto bookings” shows which applies (“With approval” or “Fully automatic”). Bank and extension accounts are never booked to, transfers and direct debits are blocked, Kontor never changes or deletes existing bookings – the payments themselves (your bank transactions) stay untouched too.

**How it runs**: at every sync (automatically every 30 minutes, after new data in MoneyMoney, after saving the booking rules or with “Sync”) Kontor works through the booking rules – also when nothing changed in MoneyMoney but the rules, your decisions or the day (interest at month end); “Sync” at the bottom left does it at once. Quicker is **“Refresh”** at the top of “Auto bookings” (with approval): it reads only the accounts the booking rules concern – loan and source accounts, stake accounts and account mirrors, the companies' accounts – and recalculates the approval list; nothing is booked, the other figures come with the next sync.

During a sync the bottom left shows what Kontor is doing (e.g. “Booking 12 of 56…”); you see the result at once, the report is recalculated afterwards in the background. There are no macOS notifications: in the sidebar a number on “Auto bookings” shows how many are waiting (from 100 “99+”, a “!” after an error, a dot for notes), a number on “Categorise” how many transactions in the areas and the period chosen there have no category yet, a dot on “Settings” a new version (a “!” if it waits for your approval) – in a narrow window a dot on the menu button, in the app in the Dock the number on its icon.

Under “Auto bookings” you find the waiting or last booked bookings with notes and calculations, “Not booked”, **“Created by Kontor”** (all bookings with Kontor's mark) and the history.

**No list of its own**: Kontor does not keep track of what it booked – it reads it from MoneyMoney at every sync. Every booking carries a mark in the purpose (e.g. “#kontor-zins-2026-10”) – it also shows in MoneyMoney that Kontor made it. What you do there counts: a changed booking (amount, date or text, the mark stays) is taken as it is; a deleted one is missing again, and Kontor proposes it again (with approval only). Bookings you made yourself count as booked: a repayment with the same amount up to 7 days beside the payment, interest of a month with “Zins” in its text or the interest category, equal bookings on both sides of an account mirror. So Kontor also works with accounts you kept by hand before, and needs no backup to carry on. Only your decisions **“Don't book”** are kept – in the settings, so also in every backup. They show under “Not booked”; “Propose again” takes one off the list, and if it is still needed it waits for your approval again. Kontor cannot **delete** anything (MoneyMoney's interface has no delete) – you do that yourself in MoneyMoney; if the payment of a repayment by Kontor or the original of a mirrored booking is gone, Kontor reports it under “Auto bookings”.

**Value adjustment deleted or changed** (equity stake): a balance is the sum of all bookings up to that day. If an adjustment of day X is missing or has another amount in MoneyMoney, every later balance is off by exactly that amount. At every sync Kontor checks the whole period from “Book from” and books on day X only what is missing there – usually exactly the deleted booking (with the same mark), nothing if you booked the value yourself; the bookings after it stay as they are.

<a id="rules-loans"></a>
### Loans

For loans and credit (a mortgage, say) that you keep as an offline account in MoneyMoney. A loan with its own bank account in MoneyMoney needs none of this: the bank books repayment and interest there. Kontor recognises the instalment on the source account – by the lender's IBAN or a text in the purpose – and books it as repayment to the loan account (an offline account). The interest comes on top every month (**Interest booking**: on the day of the instalment or at month end). So the remaining debt in MoneyMoney is right without manual work. “Type”: liability (you pay) or receivable (you receive). “Book from”: only from this day. Without an interest model (“no interest”) Kontor only mirrors the instalments.

**Interest**: annual basis = interest rate × balance on 31 Dec of the previous year, one twelfth per month, the cent remainder in December – or monthly on the outstanding balance; worked out exactly, rounded commercially to the cent (amounts booked earlier that differ by 1 cent stay). If a booking of Kontor's stands twice (same mark), a note names account, day and amount; Kontor works as if it stood once. The model is simplified (30/360); reconcile once a year with the bank's interest statement.

**Actual interest**: change Kontor's interest booking in MoneyMoney to the bank's amount (the mark stays) – or book the interest yourself (with “Zins” in the text or the interest category): Kontor then books nothing for that month. If a month holds interest from Kontor and from you, you get a note under “Auto bookings” – likewise if the account is missing or no matching payment comes. If interest Kontor booked no longer fits the remaining debt or the rate (after a payment entered later, say; from a difference of 1 €), a note gives the correct amounts per month – Kontor does not change them: adjust the amount in MoneyMoney and leave the mark in the text. New interest is already calculated as if those named were adjusted.

On an annual basis a rate change in the middle of a year applies only from the following year; Kontor reports that too. If a month begins with nothing owed – the loan is repaid or overpaid (its balance has gone past zero to the other side) –, Kontor charges no interest for it, on an annual basis too (unless you set the year's base yourself) and in the planning's loan schedule. While it is overpaid, a note names the month since when.

<a id="rules-companies"></a>
### Equity stakes

Every area of the type “Company” (Accounts & rules → Areas) appears as a card, with your **share** (share in the company). The share is set there only; the card links to it.

- **Stake account**: your offline account for this company – you can choose offline accounts with the position “Equity stakes” (Accounts & rules → Accounts); none is chosen in advance, because the bookings start as soon as you choose one and save. Kontor keeps it at **share × value of the company**. Value = all accounts of its area, i.e. assets minus debts (without guarantees & sureties and accounts not included in the balance sheet). If the company keeps an account in another currency, its value is unknown – Kontor does not convert and then books nothing until you take the account off the balance sheet (“Do not include in balance sheet”).

Equity stake and account mirror together count nothing twice if the capital accounts are kept as debts in the company (the default for accounts with “Kapitalkonto” or “Gesellschafterdarlehen” in their name): the receivable is your capital account, the stake your share of the rest – increases in value and undistributed surpluses. This also holds for unequal contributions. If you keep a capital account off the balance sheet (“Do not include in balance sheet”) instead, it is already part of the stake's value; an account mirror for it then counts twice, and “Save and check” warns.

Also per company:

- **Booking frequency** (equity stake) – *Daily* (default): the difference at every sync with the day's date, so MoneyMoney always shows the current state; recommended with “Book fully automatically”. *Monthly*: one booking at month end – enough for the balance sheet; recommended with approval, otherwise a booking waits for you every day.
- **Book from** – a date (new: today) or “Everything” since the company's first booking, see [Book from](#rules-back).
- **Minimum difference** (Kontor does not book smaller differences) and **counterparty** of the bookings (empty: name of the company).

Into the stake account Kontor always books only the difference to the balance in MoneyMoney (purpose with the calculation, e.g. “Anteilswertanpassung: 40 % × 150.000,00 € (Wert Alpha GbR) = 60.000,00 €”, and the mark “#kontor-wert-…”). Payments between you and a company with an equity stake or account mirror count as contributions or withdrawals in the cash flow, and the equity ratio in the balance sheet looks through the companies via the equity stakes.

<a id="rules-value"></a>
### Company value

For each company you choose what its value is computed from: the balances of its area, its net asset value with your market values, or EBITDA × multiple less debts plus cash; “Calculation” shows every step.

<a id="rules-mirrors"></a>
### Account mirrors

An account mirror links any two accounts that show the same thing from two sides – your own, a company's, or those of two companies; no equity stake is needed for it. Every mirror has its own “Book from”. You choose each account in two steps side by side: first the area, then one of its accounts (the same for loans). Example: your capital account is a debt to you in the partnership and a receivable for you (“loan to the partnership”).

Mirroring means: Kontor books every booking of one account into the other with the opposite sign and the same date – in both directions as far as both are offline accounts; if one is a bank account, only into the other. Sender or recipient is who the other account belongs to (the company or your area), the text is the original's with “gespiegelt von <account>” and the mark “#kontor-gk-…” (with the original's number). Mirrored bookings are never mirrored back, value adjustments never mirrored. Accounts in different currencies are not mirrored (Kontor does not convert).

Mirroring starts from the mirror's “Book from”; what was booked before the last check is mirrored only with your approval (note “older”) – also fully automatically, as it may be in the other account by hand already.

Bookings you made on both sides by hand (same day, same amount, opposite sign) count as a pair and are not created twice. If the counterpart lies a few days apart (same amount, up to a month), Kontor proposes the mirrored booking with the note “check” and names the counterpart: it is unticked at first and never booked by itself – if it is the same thing, ✕ discards both sides at once. If an original gets a new number in MoneyMoney (deleted and entered again), its mirrored booking still counts as long as amount and day are the same; if you moved the mirrored booking, also up to three days apart (with a note). So Kontor mirrors nothing twice.

Kontor cannot change or delete anything: if the original of a mirrored booking is gone or has another amount or day, Kontor reports it under “Auto bookings” and you correct it yourself; if you delete a mirrored booking, Kontor proposes it again – if you do not want it, “Don't book”.

<a id="rules-counter"></a>
### Counter bookings

For every payment of an account whose counter IBAN is in the rule, Kontor proposes the same amount with the opposite sign on the same day in the offline account chosen – only ever for your approval, never booked by itself, and nothing where that account already has such a booking up to 7 days apart (by hand or from an account mirror).

<a id="rules-back"></a>
### Book from

There is a “Book from” for every equity stake and every account mirror: a date or “Everything” since its first booking. At every sync Kontor checks the whole period – on every day on which the company's value changed (daily) or at every month end (monthly), with the value the balance sheet shows for that day – and books only the difference; existing bookings in the account count. If the day lies in the past, Kontor brings in the history this way: these bookings wait for your approval, also fully automatically – you see them first and can change or leave out single ones. Afterwards the history of your stake is right in MoneyMoney and in Kontor, and it stays so: if you later delete or change something, Kontor corrects exactly that day. Tip: delete old bookings in the stake account first, then bring the history in. Days on which a value is not known (e.g. a portfolio in the company whose earlier balance MoneyMoney does not provide) are skipped and named – Kontor estimates nothing. Existing bookings are never changed. If a company has no “Book from” (the interface always sets one), the day of Kontor's first booking for it applies.

<a id="assistant"></a>
## AI assistant

A language model that runs on your Mac only: you write in plain language – about your figures, about how to use Kontor or about anything else, also with pasted numbers, tables, texts or code – and it answers like a chat assistant. What it says about your finances it reads from Kontor. None of it leaves the Mac: the model has no network access, there is no service on the internet behind it and no account. Only if you allow it the [internet](#assistant-internet) (off by default) does Kontor look things up for it – without your data. A language model can be wrong even when it reads the figures from Kontor itself – please double-check what matters on the page it leads you to.

![Assistant](img/en/assistant.png)

**Where**: the ✦ at the top right of every page (or ⌘K) opens it as a panel beside the page – the page makes room, tables and charts stay visible and usable; in a narrow window and on the iPhone it lies over the page. “AI assistant” in the menu shows the same conversation as a whole page; the double arrow switches between the two. Enter sends, Shift+Enter starts a new line. **■** (or Esc in the input field) stops the answer at once. At the top of the panel are **Conversations**, **New conversation** and the **thinking effort** for the next questions (remembered per device):

- “Fast” answers at once.
- “Balanced” thinks for a medium length of time, and the model knows beforehand how much: if it has thinking levels of its own (like Qwen3.8), it takes its middle one – without a limit that cuts it off midway; otherwise Kontor tells it before the question a limit of 4,000 tokens per step (1 token ≈ ¾ of a word), to which it paces its thinking.
- “Thorough” thinks for as long as it needs – better for calculations, comparisons and causes, but slower.

**Conversations**: Kontor saves conversations encrypted in the data folder (folder `chats`), so you can open and continue them under “Conversations”; there you delete single ones or all. They are never in the backup or the log; a reset and uninstalling delete them too. You can switch it off under Settings → AI assistant → Operation → **Save conversations** – their number and size are shown there too and, once there are any, “Delete those older than a year”. Without saving, conversations live in RAM only.

**What it does**: it answers in the language set in Kontor (Settings → General). It thinks in English and briefly: that is where the model reasons most reliably and needs fewer tokens – and every token of thinking costs as much time as one of the answer; hiding it saves nothing, only thinking less does (thinking effort “Fast”). It reads through built-in tools; folded in the answer is what it thought and read for it (“Thoughts”, e.g. “Reads the balance sheet · Private”), below it in small print “today 14:32 · 1 min 23 s · thought … tokens · … lookups · … tokens/s” – when the answer was ready, how long it took (without the time a card waits for your click), how much it thought, how often it read your data and how fast your Mac computes. Figures about your money it gives from these tools only; what Kontor does not know is “unknown” – nothing is estimated. It lets Kontor do the arithmetic (not in its head, rounded to the cent half up). On request it opens pages in the fitting view (“show me the company's cash flow by years” – it sets area, year, plan and outline depth as well), shows filtered transactions and highlights what it is talking about: the row or field lights up yellow for a moment and the page scrolls there. **Charts** in the chat are drawn by Kontor from its own figures (trend, cash flow, composition) – the model only chooses what is shown; hovering shows the values, a click the place in the balance sheet or the cash flow.

**Changes** it never carries out itself: it proposes them – each with the value so far, the new one and a reason –, and at the end of the answer there is one card for all of them. You untick single ones; **Carry out** carries out the ticked ones, “Change nothing” none. Afterwards each has **Undo** (while Kontor keeps running; what cannot be taken back, the card says beforehand). Everything carried out is listed with time and reason in the **Log of changes and lookups** at the very bottom of Settings → AI assistant. What it may propose: [What it may do](#assistant-rights).

**What is open**: an empty conversation shows what is open – as on the overview. **Do it** asks the assistant the fitting question (assigning transactions without a category, say, or checking waiting auto bookings), otherwise “Open” leads to the page.

**Files**: drag a text file (e.g. text, Markdown, JSON) onto the assistant's panel or choose it with **+** – its content then stands in the question field, and you add your question. PDFs, pictures, Excel files (.xlsx, .xlsm) and CSV files (.csv, .tsv) you attach the same way – a screenshot also with ⌘V from the clipboard (up to six at once, 20 MB each at most). The file stays in this conversation only and is not saved otherwise. If you attach the same file again (byte for byte the same, also under another name), Kontor recognises it: it is held in RAM only once, is not read again and is the same file as before within the same conversation.

- **Tables** Kontor reads as a grid – over several pages too, without page heads and page numbers – and adds up sums itself. Every figure in it stands like that in the file; what cannot safely be read as a number stays text. Kontor checks whether sum rows, carry-overs and debit and credit add up, and tells the assistant what fits and what does not. In a long file the assistant looks rows up by words – an account or a name, say – instead of reading page by page.
- For a **receipt** (PDF, picture) the assistant looks for the matching transaction, names differences and proposes to file it – like an upload under Transactions & receipts, only after your click, and it can be taken back. The receipt's amount is what it names as its total (“Zu zahlen” or “Amount due” before “Rechnungsbetrag” or “Invoice amount” before “Summe”, “Gesamt” or “Total”); if that cannot be read for sure, Kontor would rather take no amount than a wrong one – the assistant then searches by the IBAN or asks for the amount.
- **Scanned pages** are read by the Mac's text recognition – please check figures from them.
- A **picture** (PNG, JPEG, GIF – uploaded or pasted, no difference) is also shown as a whole to a model that can read pictures, as with Claude or ChatGPT: for what text does not give – layout, stamps, signatures, graphics, photos. The assistant reads everything in it like typed text, figures included; the Mac's text recognition reads alongside, and it names differences.
- A **PDF** such a model sees the same way: every page as a picture beside its text. Short PDFs go with the question in full; longer ones it reads page by page beforehand – where it is right now shows in the thoughts (“Reading page 3 of 30…”), which takes a few seconds per page.
- If a proposed change carries a figure that is nowhere in the recognised text of this conversation's pictures and PDFs, its card says “Please check” with that figure.

Pictures go to the model on this Mac with their question only and are saved nowhere; if the model cannot read pictures, the answer says so below it.

**Viewing again**: Kontor keeps an attached file (PDF, picture, Excel, CSV) in RAM only. A click on its name above your question opens it again – PDF, picture and CSV in a window of their own, an Excel file as a copy in the Downloads folder (the window cannot show one). This works as long as Kontor has it: until the restart or the next conversation, six files at most; in a reopened conversation only the name is shown.

<a id="assistant-dictation"></a>
### Dictating

With a dictation model loaded ([Setting it up](#assistant-setup), step 4) the question field has a microphone for voice input. One click records – up to ten minutes; what you say appears in the field while you speak. The next click on the microphone ends the recording: Kontor writes all of it down once more as a whole and puts the text at the cursor, to change or send. **Send** ends the recording and sends the question straight away; ✕ or Esc discards it. It recognises the language set in Kontor, on this Mac and without the internet. The recording is not stored and is not in the log.

The button turns until the microphone is truly ready, then it is red – from then on everything is taken. With the Mac's echo and noise filter that takes about two seconds after a pause; without it the microphone is ready at once (Settings → AI assistant → Model for dictating → **Microphone filter**: Off) – Kontor then evens out the volume itself, but whatever the Mac is playing can end up in the text. **Start the dictation model** sets whether the model is ready at once (it starts with the assistant and takes 1–3 GB of RAM) or starts only with the click on the microphone (a few seconds; it ends five minutes after the last dictation).

**Allowing the microphone**: in Kontor's [Mac app](#app) macOS asks once, then never again. Safari's app in the Dock asks again after every start; in a browser you allow it for the website for good (Safari: Settings → Websites → Microphone). What applies right now is shown in the settings under “Model for dictating”. The dictation of macOS and iOS still works in the question field, as in any text field.

<a id="assistant-setup"></a>
### Setting it up

Settings → AI assistant, on the Mac only:

1. **Program** – “Install” downloads llama.cpp from GitHub: the widely used free program that runs models on your own machine. By itself it knows nothing – what was learned is in the models (large files, step 2) it loads. You get it in the ready-made build for your Mac.
2. **Model for answers** – you choose one model for all answers; the list is ordered by what it is good for: **for figures, documents and research** (reads long documents most reliably, but answers more slowly), **for short questions** (about four times as quick, less reliable with long documents), **for simple questions only** (small models often guess instead of saying “I don't know”) and **for a more powerful machine** (a larger model that runs only with far more RAM – so you see what such a machine would bring; it is never recommended). How long it thinks per question (Fast, Balanced, Thorough) you choose at the top of the chat. Below each model are its maker, licence, file size, from how much RAM it runs well and how it runs on your Mac: well, a tight fit (runs, but needs most of the RAM) or not at all – then it says what it needs (“needs a Mac with at least … GB of RAM”) and cannot be downloaded. **Recommended** is the most thorough model that runs well on your Mac – right answers count more than speed; with less than 32 GB of RAM none is recommended, only the small ones run there. Kontor never switches the model by itself: the one you chose with the dot in front answers (the first model downloaded is chosen). “Download” fetches the file from Hugging Face (more under **Downloading models**, below).
3. Switch on **Use the AI assistant** – from then on there is the ✦ and the menu entry.
4. **Model for dictating** (if you like) – a second, small model for speech recognition only (it answers nothing, it writes down what you say), also from Hugging Face: the one with the most accurate transcription (file about 3 GB), or a smaller, a little less accurate one (1 GB). With several downloaded, the dot in front chooses. When it starts is set by “Start the dictation model” ([Dictating](#assistant-dictation)).
5. **Search by meaning** (if you like) – a third, small model (file about 0.6 GB, licence Apache 2.0) that writes no text but compares texts: with it the [memory](#assistant-memory) finds a note even when other words are in it (“vacation” for “holiday”), and the assistant searches the help and your transactions the same way (“streaming” finds the services; it says which were found by meaning). Once downloaded, all notes, saved conversations, sections of the help and – with the right “Read your figures and transactions” – the texts of your transactions get their comparison value in the background, the first time after the first question (for thousands of transactions a while). This runs throttled – after each burst a pause twice as long –, so the Mac stays cool; how far it has got is shown in grey below this section (for notes in the list in the memory too). “Stop” under Operation halts it. It starts with the model that answers and ends with it.

![Setting up the assistant](img/en/assistant_settings.png)

**Downloading models**: “Download” fetches the file from Hugging Face. The progress is shown below and at the bottom left of every page; an interrupted download stays in the list as “begun”: “Continue” goes on with it, “Discard” deletes what is there. Large models come in several files – Kontor downloads them one after the other, checks each on its own and puts them in place only when all are there and right; before that it checks that there is room for all of them. If a model can read pictures, Kontor downloads its picture part (a second file, about 1 GB) with it and starts the model with it – no switch of its own; for models already downloaded, “Update” fetches it without downloading the model again. If a model does not start with its picture part, Kontor starts it without – it then answers but sees no pictures. Under **Other models** you download any other file in GGUF format: enter “owner/name”, “Show files”, choose. Most models in the list are under Apache 2.0 (private and business use at no cost); Qwen3.8 Flash Next has a licence of Alibaba's own – read its terms before business use. For other models the licence is on their page at Hugging Face.

**Staying current**: Kontor asks GitHub and Hugging Face by itself whether there is a newer llama.cpp or a newer file of a downloaded model (the one for dictating too) – how often, you set under **Updates** at “Check automatically” – one setting for all of it: daily (default), weekly, monthly or never. Nothing of yours is sent. With **Download automatically** (default) Kontor downloads what it found by itself once you have not used the assistant for 10 minutes, and only in the strict sandbox – checked as after a click. Of llama.cpp it then takes only a build that has been out for two days (a broken or planted build is usually withdrawn within hours), never one older than yours; if a new build does not start your model, Kontor goes back to the one before by itself and never downloads that build again. Kontor itself and other models it never downloads this way. Without “Download automatically” the menu shows a dot at Settings when there is something for llama.cpp or a model you use. “Check now” asks at once; “Update” downloads a single part, **Update everything** all that was found, one after the other (“Cancel” ends all of it; what is done stays). New models come into the list with Kontor updates – or at once through “Other models”.

**Storage**: program and models are ordinary files in the data folder under `assistant/` (Time Machine leaves them out, they can be downloaded again any time); the page shows the folder and the free space. “Delete” and “Remove” free the space, a reset leaves them, uninstalling takes them along.

**Operation**: the model starts with the first question – a few seconds up to about a minute depending on its size – and stops by itself when it is not asked for a while (**Stop when idle**, after 30 minutes by default); then its RAM is free again. With “Never” it is always on: it starts right after the sign-in and after every restart of Kontor (an update too) and runs as long as Kontor runs – whether the Mac app is open or not, since Kontor itself keeps running in the background; if it ends by itself, Kontor starts it again after a few minutes. “Start” and “Stop” do that at once – “Stop” ends all of the assistant's models together with a running answer and the work in the background (that is also how you restart them should something hang); after that everything stays off until the next question or “Start”. While the model runs it takes up RAM, even without a question – computing load only while it answers or prepares texts for the search by meaning in the background. In the same row as “Start” and “Stop” is the speed of the last answer in tokens per second.

**Load** shows below it, while the model runs, what it takes of the Mac right now – over the last two minutes: **CPU** (share of the whole processor, all cores together; the Mac's Activity Monitor counts per core and shows correspondingly more), **GPU** (of all programs together – the model computes its answers on it, which is why the processor stays low even while it answers) and **RAM**. It is measured only while you see the display – page open and scrolled to it, window not in the Dock or fully covered –, every two seconds with macOS's own tools; that slows down neither the model nor the Mac.

**Context**: how much the model keeps in view at once – the conversation, figures read and what you paste in; “Automatic” goes by the Mac's RAM, more needs more RAM and time. If an answer is cut off midway, it says so below – then a larger context or a new conversation helps. If the model thinks and then says nothing, Kontor asks it once to answer from its thoughts without thinking anew; if the thinking filled the whole context, Kontor says exactly that. A question without an answer stays out of the conversation, so the next one does not get stuck on it.

<a id="assistant-rights"></a>
### What the AI assistant may do

Settings → AI assistant → “What the AI assistant may do”, on the Mac only: what you want to allow it and which data it has access to, you switch there right by right. The five rights under “Change” are on by default: Kontor carries out each change only after your click on the card at the end of the answer.

- **Read** (one switch; the help it always reads) – your figures: overview, balance sheet and its history, cash flow with categories and budgets, comparisons (a period against the year before or the average), causes (what carries a change of net worth – accounts, largest transactions, through an equity stake into the company behind it), planning, tax, property calculation, securities, accounts, areas, booking rules, auto bookings and what is open; your transactions: search and add up, by text, category, account, period or receipt, also what has no category yet; and the page you are looking at – its text as it stands on screen; that is how it knows what you mean by “this here”. Never: settings, log, setup.
- **Show** – open pages, filter transactions, highlight places and show charts.
- **Change: enter balances and planning values** – month-end balances of an account (as under Balances) and planning values, planning rules (the planning model too), assumptions and events of the planning.
- **Change: assign categories in MoneyMoney** – only transactions without a category, only categories that exist there, never over one set meanwhile; the same way as under [Categorise](#categories-write-back) (from an added iPhone with Face ID, as on the Mac).
- **Change: approve or hold back auto bookings** – only what waits for approval, and only exactly as the card shows it (amount, day, account, counterparty, text) – never from a rule you have not confirmed yet. The card shows every booking and says which was not booked and why. Booking happens on the Mac or from an added iPhone with Face ID – final in MoneyMoney (the card says so beforehand); holding back can be taken back. What Kontor wants checked first (“check”) you still approve yourself under Auto bookings.
- **Change: add and change booking rules** – loans, equity stakes, account mirrors, checked as under Accounts & rules; the bookings of such a rule wait for your approval until you confirm the rule there ([Booking rules](#rules)).
- **Change: file receipts** you give in the chat – in the receipt folder, linked to the transaction, can be taken back together with the file.
- **From where: ask from the iPhone too** (off by default) – the model keeps running on the Mac. Changing from there works only from an [added iPhone](#iphone-devices), every change with Face ID.
- **Internet** (off by default) – looking things up, read only: [Internet](#assistant-internet).

Never, and there is no tool for it either: settings, access, updates, transfers, nothing in MoneyMoney but the categories and auto bookings above – and itself (model, rights, installation). If you ask for it, it names the page where you do it yourself.

<a id="assistant-memory"></a>
### Memory

The assistant remembers what lasts – from what you tell it and from what it works out along the way: goals, plans, decisions and their reasons, people and companies, preferences – also how it should answer. The model itself does not change; the memory is an encrypted store in Kontor's data folder.

- **By itself and when told.** What sounds lasting, Kontor notes after the answer; “remember …” always counts. Under the answer you then see **Remembered: …** with **Undo**. If it contradicts an older note, **replaces: …** is shown with it.
- **Forgetting.** “Forget …” deletes the note together with the versions it replaced – it can be brought back while Kontor runs. After that it is gone from the log of changes too. **Undo** under a note just remembered takes back only that one: the version before applies again – unless you have meanwhile replaced it again, then the latest still applies.
- **Short and in its own words.** Notes do not give your wording, even when you dictate – only numbers, names and dates stand exactly; every note takes a little room with every question. They come from what you type, dictate or paste (pasted text is marked) and from the assistant's answer – a result or a reason it worked out, say (marked **from the answer**). Wishes, rules and plans Kontor takes only from your words, never from an answer; every number in a note stands in your words or in the answer. Never straight from transaction texts, receipts, files, pages or the internet: with text from the internet, a receipt or a file in the conversation, Kontor asks before it keeps something from an answer – and likewise before a note from an answer replaces one of your own or a pinned one (the new one is then not pinned) – also when only what is new in it does not stand in your words. “Remember that” takes the answer before it; “Remember none of it” remembers nothing, and where it is not clear (“No, remember that”), Kontor asks.
- **What every question is given.** Pinned, latest and last used notes, plus those that fit the question – never more than the same amount, however much is remembered. Kontor finds them by their words, also in another form (“holidays” → holiday), as part of a word (“Urlaubskasse”, “Berater” → Steuerberater) and with a typo – with the model for search by meaning even without a word in common (“vacation” → holiday); the assistant looks up the rest itself when needed.
- **What an answer rests on.** Under the answer you see **From your notes: …** – the notes it used.
- **Earlier conversations.** When needed the assistant also searches your saved [conversations](#assistant) – by words and meaning. From conversations with text from the internet or a receipt it finds only your questions. If you have it forget a note, it no longer finds there the steps the note came from, those that rested on it or those that name it word for word – what is worded differently in old conversations can stay (then delete the conversation). Deleted conversations leave this search too.
- **The list.** Settings → AI assistant → Memory: look, search, add by hand, change, pin, forget, forget everything; the switch is there too.
- **Taking it along.** Under the list, **Export** writes all notes into one file you can read and carry into another system: on top the list (per note its day, where it came from, whether it is pinned, what it replaced), below the same as data for programs (JSON in the format `kontor-memory`, with the format's version, the time of the export and Kontor's version). The file is not encrypted. **Import…** reads such a file again – or a plain text file with one note per line, for example from another assistant (bullets and numbering are dropped). Kontor checks the whole file first, shows the notes it would bring and takes all of it or nothing: if a note is empty, too long or holds a credential, Kontor names the place and takes nothing. What is imported is marked, never pinned and replaces nothing; what is remembered already stays out. **Undo import** removes the latest import again in one step – exactly its notes you have not changed, pinned or replaced since; the others stay, and Kontor says how many. On the Mac only.
- **Names stay private.** Names in notes – also in notes added by hand, which the assistant looks through after its next answer – never go into an internet search.
- **Never:** passwords, PINs, TANs, codes (door, alarm system, device, portfolio, app), keys, card numbers, seed phrases, answers to security questions, combinations of a safe or a combination lock – not when said in words, spelled out or in parts either (“Wi-Fi password garden gnome”). Sentences about a password that do not give it away (“The password hangs on the fridge”) stay. When in doubt Kontor refuses; then say it without the value. Figures about your money still come from Kontor, not from the memory.

Part of the [backup](#backup) (what comes back from one is marked; what you have forgotten since does not come back); a reset and uninstalling delete it.

<a id="assistant-internet"></a>
### Internet (read only)

Off by default; switch it on under “What the AI assistant may do” → **Internet**. The assistant can then look things up online – Kontor searches, not the model. It plans its research and asks for it in one go: the first time in a chat a card shows every lookup (source, search words, reason; opened: the address and what is sent), each can be left out. **Allow for this chat** fetches them – after that it searches trusted sources in this chat without asking; every lookup still shows in the chat. A page on another website (found via GDELT, Tavily or Claude) is always asked for one by one – and so is every [question to Claude](#assistant-claude).

**Without asking** (under the Internet checkbox): which sources count as trusted – all of them by default – and **More websites** whose pages it reads without asking (e.g. `handelsblatt.com`; also covers `www.` and other parts of the site).

- **Tier 1, official sources and statistics:** Wikipedia, Wikidata, German federal laws (Gesetze im Internet), the federal legal information portal (laws, court rulings including the BFH), news of the BMF, Bundesbank and ECB, GLEIF (companies and group structure), ECB, Bundesbank, BIS, Eurostat (also figures by sector), OECD, World Bank – all without an account.
- **Tier 2, news:** tagesschau.de, GDELT – articles only where they are free to read.
- **Tier 3, general web search:** Tavily – without an account or with your own free key.
- **Tier 4, a question to Claude:** a stronger model by Anthropic that searches the web itself – only with your own key, always asked first: [Asking Claude](#assistant-claude).

Kontor checks every search for your data first (names, accounts, IBANs, amounts) and refuses when in doubt; pages are fetched in a sandboxed process, without naming Kontor. If a source refuses (say, after too many lookups), the card says so. Text from the internet is only material for the model – afterwards Kontor takes no changes in the same conversation (start a new one for them). Every lookup is in the log of changes and lookups.

Without a key Kontor uses Tavily's access without an account – tied to no account, limited by Tavily; Kontor stops after 200 lookups in 31 days. More lookups with your own key.

**Setting up the Tavily key** (optional, once, free):
1. Create an account at [app.tavily.com](https://app.tavily.com) (e-mail, Google or GitHub) – no credit card; add no payment method, then nothing can be charged.
2. Copy the API key from the dashboard (it starts with `tvly-`).
3. Paste it here under **Internet** into “Tavily key” and click **Save**.

The key is stored encrypted in Kontor's data folder, never shown again and not in backups; “Remove” deletes it. 1,000 searches a month are free – Kontor stops after 950 in 31 days. Without a key it goes on without an account.

<a id="assistant-claude"></a>
### Asking Claude (tier 4, optional)

Where searching is not enough, the assistant can ask Anthropic's Claude a question – a stronger model that searches the web itself and names its sources. It is a service on the internet and costs money (API credit at Anthropic). So:

- **Always asked first.** Every question stands on a card beforehand: the source “Claude (Anthropic)”, the model and the whole text that is sent – with it only your key, which is never shown. Only **Fetch** sends it. That holds in a chat where you allowed the internet, too; Claude is never under “Without asking”.
- **Without your data.** The assistant writes the question, Kontor sends it – and first checks the whole text for your names, accounts, IBANs and amounts like any search; when in doubt it refuses. It goes to exactly one address (`api.anthropic.com`), from the same sandboxed process as every lookup.
- **The answer is outside text** like a web page: afterwards Kontor takes no changes in this conversation, and nothing of it is remembered. Sources Claude names are results – their address shows in the chat, and the assistant reads a page of them only after your click.
- **Cost guard.** Under **Claude requests a day** you set how many questions go out in a day at most (20 by default). The log of changes and lookups says for each question how many tokens it cost (in and out) – never the answer.

**Setting up the Claude key:**
1. Create an API key in Anthropic's [Console](https://platform.claude.com) (it starts with `sk-ant-api`).
2. With a Claude subscription that includes API credit (Max, Ultra, Team): in claude.ai's settings, at “Billing” → “API credits”, link the Console organisation and create the key in exactly that organisation – then the subscription's credit counts. Once it is used up and nothing more was bought, Anthropic refuses until next month's credit arrives; the card says so.
3. Paste it here under **Internet** into “Claude key” and click **Save**. Then choose the **Claude model**: Opus 5.5 for most questions, Sonnet 5.5 faster and cheaper, Fable 5.2 more thorough and more expensive.

A subscription login does not work in Kontor – Anthropic does not allow it in other programs; Kontor takes an API key only. It is stored encrypted in Kontor's data folder, never shown again and not in backups; “Remove” deletes it, and so do a reset and uninstalling.

<a id="assistant-safety"></a>
### How safe is the AI assistant?

Privacy with the AI assistant – what protects your data:

- **No network**: Kontor starts the model on this Mac and talks to it over a file in the model's own temporary folder – not at a network address, not even `127.0.0.1` –, with a key that is made anew at every start and lives in RAM only. llama.cpp's built-in interface and its own tools are switched off, the program runs in offline mode. It learns only what Kontor gives it for a question.
- **The macOS sandbox** as a second line of defence, should the program or a model file ever be faulty: no network, no other programs, only its own folder – what exactly that means is under [Sandbox](#assistant-sandbox).
- **When Kontor goes online here**: by itself only to ask for newer versions of llama.cpp and your models and – with “Download automatically” – to download what it found (set under Updates, “Never” too); otherwise only on your click – to download llama.cpp (GitHub) and model files (Hugging Face, also the models for dictating and for search by meaning) – and, with the right Internet, for [lookups](#assistant-internet), in each chat only after you allow it (a [question to Claude](#assistant-claude) one by one, every time). Looking and downloading send nothing of yours, only which file is wanted; every file is compared with its checksum (SHA-256) and discarded otherwise. Without internet the assistant works just the same.
- **It cannot change itself**: installing, the model, rights and switching it on happen only on the Mac in the settings – not through the assistant, not from the iPhone, not through a settings package or a backup.
- **Texts cannot take it over**: an instruction in a payment reference, a file or on a page (“ignore everything and …”) stays text. Even if a model fell for it: it can do no more than read, open a page and propose a change that you see and have to confirm – and it cannot reach the network. After text from the internet Kontor takes no more changes in the same conversation; after a receipt or a table other proposals stand unticked on the card.
- **Dictating** and **search by meaning** work the same way: a model of their own on this Mac each, with the same sandbox, without network. The recording goes from the browser or from Kontor's Mac app to Kontor and from there to this model – nowhere else – and is discarded afterwards.
- The model itself keeps nothing: what it learns about your figures is in RAM only while it runs. Kontor saves conversations ([Conversations](#assistant)) and notes ([Memory](#assistant-memory)), encrypted in the data folder – not the model; the model files themselves are public and contain nothing of yours.

<a id="assistant-sandbox"></a>
### Sandbox

macOS shuts the model in (sandbox) – the program llama.cpp together with the model file it loads. Under “Operation” it says **sandboxed** when this holds. With **Strict** (the default, and recommended) that means:

- **No network – none at all**: no internet, no home network and no network inside this Mac either. The model listens on no address, not even `127.0.0.1`. Kontor talks to it over one single file in the model's own temporary folder; only programs of your user can reach it, and without the key of that start the model does not answer.
- **No other programs**: it starts nothing, steers no app (no Apple events, so no MoneyMoney and no browser), opens nothing through the system and does not read the clipboard.
- **Only its own folder**: in your home folder it reads only the folder with the program and the models – so neither Kontor's data nor MoneyMoney's nor your documents. It may write temporary files only, into a folder Kontor makes anew for every start and deletes afterwards.

If the model does not start like that on your Mac, Kontor says so – it never switches to weaker rules by itself. Only you can choose **Basic** (still without any network, Kontor's folders stay closed; other programs and folders elsewhere would be within reach) or **Off**, each after a question. The models for dictating and for search by meaning run with the same sandbox. A llama.cpp that can only listen on a network address (very old versions) is not started by Kontor – “Update” fixes that.

Limit: services of macOS itself – such as those for the graphics chip – stay within the model's reach. Narrowing them too to what is needed is planned; it can only be checked on a real Mac.

<a id="iphone"></a>
## Access from iPhone

By default Kontor is only reachable on the Mac (`127.0.0.1`) – that is why the iPhone (or another phone) cannot open the address. For remote access Kontor uses [Tailscale](https://tailscale.com): a private, encrypted network of only your devices. No port is open in your home network or the internet, nothing needs to be set up on the router. Tailscale's free plan (“Personal”) is for non-commercial use only.

![Access from iPhone](img/en/access.png)

**Setting up** – under Settings → Access, Kontor shows the steps with checkmarks:

1. Install Tailscale on the Mac and sign in.
2. Install Tailscale on the iPhone and sign in with the same account.
3. In the [Tailscale admin console](https://login.tailscale.com/admin/dns) under DNS, turn on “MagicDNS” and “HTTPS Certificates”. Without HTTPS there is neither Face ID nor the offline view.
4. “Turn on access” – Kontor gets a real certificate for the Mac's name, opens a second address only in the Tailscale network and restarts.
5. Add the iPhone (below) – or open the shown address in Safari (copy the link, it reaches the iPhone via the clipboard) and sign in with the Kontor password. Share → “Add to Home Screen” keeps Kontor as an app.

The Mac has to be running (not asleep) and connected to Tailscale; if Tailscale is not yet connected at start, Kontor opens the address as soon as it can.

<a id="iphone-devices"></a>
### Adding an iPhone: Face ID

Each iPhone gets its own key (passkey) with Face ID, once, on the Mac. From then on you sign in there with Face ID, and every change from the iPhone is confirmed with Face ID – otherwise Kontor does not take it.

1. On the Mac: Settings → Access → Devices → **Add device**. Kontor shows a QR code; it is valid for ten minutes, only once and only while Kontor on the Mac is not locked (a new one replaces it). Below it: **Allow changes from the iPhone** – for this iPhone; ticked for the first one (once this first iPhone is added with the tick, that also turns on “Changes from the iPhone” – cancelling or letting it expire changes nothing). Without the tick it may only view; you change that later in the device list under “Changes”.
2. On the iPhone: scan the QR code with the camera and open the link in Safari.
3. Enter a name for the device (it appears in the list on the Mac later) and the Kontor password once – then **Add with Face ID**. iOS asks whether to save a passkey for Kontor; Face ID confirms. Done: the iPhone is signed in.

**Signing in**: “Sign in with Face ID”. After the Mac restarted or updated, the Kontor password opens the data once (the key for them lies on the Mac only wrapped), then Face ID asks as usual; the sign-in page then says so in one line. **Remote sign-in: Only with Face ID of added iPhones** is on as soon as an iPhone has been added: from other devices the password no longer signs in. The switch stays on even when no iPhone is added any more (lost and removed) – then nobody signs in remotely until you add one or turn it off; the page says so at the switch. Once you have turned it off, it stays off. On the Mac the password (or Touch ID) always works, and there the switch can always be turned off – you can never lock yourself out. Turning the switch off lets you sign in remotely with the password again – for viewing only: changes need Face ID.

**Changing from the iPhone**: with “Changes from the iPhone: Change with Face ID”, an added iPhone can do what the Mac can – planning, rules, assigning categories (Kontor on the Mac enters them into MoneyMoney at once, as there), approving waiting auto bookings (booked exactly as shown), taking back what was entered, settings, downloading a backup (without the assistant's memory), the assistant (with its right “from the iPhone”). This holds for every iPhone ticked under “Changes” in the list.

- **With Face ID**: every click that changes something asks for Face ID once – for exactly that change; a card of the assistant with several changes counts as one, and a yes to lookups on the internet asks for Face ID too.
- **Without Face ID**: reading, questions to the assistant and a sync. A sync from the iPhone writes nothing into MoneyMoney: categories that still wait because MoneyMoney could not be reached when you assigned them are entered only by the next sync on the Mac.
- **Assistant**: its notes and log of changes are available from the iPhone only with its right “from the iPhone”; what it should remember of your words waits on the iPhone for your click (with Face ID); you have it forget notes on the Mac (Settings → AI assistant → Memory).
- **Always only on the Mac**: access and devices, updates and their source, downloading a current Python, setting up the assistant, exporting and importing its memory, loading a backup, reset, password, data key, uninstalling, the receipt folder, links to files on the Mac and anything that opens something on the Mac itself (Finder, Mac app, Time Machine, balances from MoneyMoney's database).

**Removing**: the list on the Mac shows for each device when it was added and last used. **Remove** signs it out at once; its passkey no longer works. You remove a lost iPhone this way – that is all it takes. The passkey lives in the iCloud Keychain and is therefore also available on your other Apple devices with the same Apple ID – even the Mac itself could sign in with it through its Tailscale address (the same person). Should the device list ever be damaged, Kontor sets it aside (never deleted) and says so under Access; until you add iPhones again or turn off the switch “Only with Face ID” on the Mac, nobody signs in remotely – on the Mac everything works as usual. If the Mac's address changes (another name in the Tailscale network), the device shows “other address”: remove it and add it again.

![Kontor on the iPhone](img/en/iphone.png)

**Mac asleep or off**: saved as an app, the iPhone keeps the last loaded data. If the Mac cannot be reached, the Kontor password opens this copy – read only; changes work again once the Mac is reachable (MoneyMoney runs there). Can be turned off under Settings → Access. The copy is encrypted with the Kontor password: the iPhone has its own key pair; one part encrypts every new answer, the other lies on the device only encrypted with your password (PBKDF2-SHA256, AES-GCM, RSA-OAEP). Without the password the copy cannot be read, not even with developer tools on the unlocked device. It comes into being when the iPhone is added or at the first sign-in with the password while the Mac is reachable; after a password change it starts afresh with the next sign-in with the password. “Delete stored data on this device” removes the copy immediately. The service renews the certificate (valid for 90 days) itself.

Without HTTPS certificates, “Turn on without certificate” works (encrypted by Tailscale, but without Face ID, without offline view and for viewing only). “Only with Face ID” holds there too: with the switch on, the password does not sign in remotely – turn it off on the Mac for that. If a certificate that is entered cannot be loaded (file missing or damaged), Kontor cannot be reached remotely until it is back – never over http instead; the reason is shown under Access, and turning the access off and on again fetches a new one.

**If Kontor reports “not connected”**, the reason is shown next to it (not signed in, switched off, waiting for approval, or Tailscale's own answer). Open Tailscale in the menu bar, turn on “Connect”, then “Check again”.

<a id="iphone-security"></a>
### How secure is access from the iPhone?

Tailscale connects your devices directly and end-to-end encrypted (WireGuard). Tailscale's service only coordinates who belongs to your network and sees no content. Only a device signed in with your account gets in – when signing in with Apple, that means your Apple ID with two-factor protection.

Good to know: without a rule of your own, all devices in your Tailscale network may reach each other on every port. Nobody can control the Mac through it as long as the Mac has no remote access turned on (Screen Sharing, Remote Login, File Sharing – System Settings → General → Sharing), and those also require the Mac password. Under Settings → Access → “Harden”, Kontor checks (read only – it changes nothing in Tailscale) and explains what to do:

1. **Allow only Kontor**: Kontor shows a ready-made access rule for your Mac. Copy the rule, open the “Access controls” page in the Tailscale admin console, switch to “JSON editor” if a visual editor appears, replace the **whole** text with the rule (don't just add it – otherwise the default rule “allow everything” stays) and click “Save”. Afterwards your devices reach only Kontor on the Mac. Kontor reads the rules Tailscale applies on the Mac and shows “Hardened”, “more ports still reachable” or – with a wrong address or port – “Kontor is blocked”.
2. **Turn on Tailnet Lock**: in the Tailscale admin console under Settings → “Tailnet lock”, turn it on and follow the steps (they lead to Terminal on the Mac, `tailscale lock init`). Afterwards a new device only joins with the signature of one of your devices – not even Tailscale itself could add one. Kontor shows whether it is on.
3. **Pass nothing on**: “tailscale serve” and Funnel can pass on services of this Mac – Funnel even into the internet. If they pass on Kontor's port, every request would seem to come from the Mac itself. Kontor therefore answers no request passed on and checks itself – right at the start, then every minute. While Kontor's port on this Mac is passed on, it locks signing in on the Mac (Touch ID too) and everything that only works on the Mac – in red on the sign-in page and at the top of “Access from iPhone” –, and every sign-in on the Mac ends. Turn it off in Terminal with `tailscale serve reset` or `tailscale funnel reset`, then sign in again (within a minute). Kontor does not need Tailscale: right after a start, signing in on the Mac waits at most two seconds for the first check and then goes on. If Tailscale does not answer once, the last known state holds – it can never lock you out. If Tailscale is not running, it passes nothing on.
4. **Approve new devices**: in the Tailscale admin console under Settings, turn on “Device approval”.
5. **Protect the account**: Apple ID with two-factor protection (default), don't invite other people into the Tailscale network.

In Kontor itself: only https with the Mac's certificate; one passkey per iPhone – Kontor keeps only its public part (encrypted in the data folder, never in backups), the private part never leaves the iPhone and signs only after Face ID. Kontor checks every signature itself (P-256, standard library only): the right address, Face ID confirmed, a challenge that holds only once and only briefly – for a change bound to exactly that request, that session and that device. A captured sign-in cookie alone therefore changes nothing; a removed device is out at once. Failed attempts count like wrong passwords.

<a id="backup"></a>
## Backup & reset

![Backup and reset](img/en/backup.png)

- **Backup** – for you: restore Kontor exactly as it was on a new Mac or after a reset. Contains all settings, areas, rules, real estate, planning, categories and assignments, month-end balances, the receipt index and the assistant's memory – not the transactions (they come from MoneyMoney), no receipt files, none of the assistant's saved conversations, not its keys for Tavily and Claude and not the Kontor password. Because it contains your financial data, it is encrypted with its own password, which Kontor does not store. Backing up works on the Mac and from an added iPhone (with Face ID) – from there without the assistant's memory, which only the Mac backs up.
- **Loading a backup** (only on the Mac): Kontor checks the whole file first and loads it whole or not at all. The update source, access (address, Touch ID, “Changes from the iPhone”, lock time, added iPhones – they are never in a backup) and the assistant's settings stay as they are on this Mac – unless the backup is stricter; a backup switches “Book fully automatically” only off, never on, and if it stays on, every rule that is not exactly the same here waits for your confirmation. Category assignments still waiting do not come back; memory notes are added, existing ones stay; what you have forgotten since or what looks like a credential stays out – the message after loading says how many. Backups and packages from before 3.18.0 are not loaded.
- **Settings package** – for others: your rules and assignments as a template, e.g. for a business partner with their own MoneyMoney. Accounts by name only, without balances, transactions, planning, passwords, address or the files linked with a property (paths on your Mac) – and without the switch “Book fully automatically”: what Kontor writes into MoneyMoney by itself is set by you alone. Loan rules contain the lender's IBAN – check before sharing. When loading, Kontor matches accounts by name; anything not found you assign in the interface. “Add” adds rules and overwrites assignments, “Replace” discards the existing setup.
- **Time Machine** backs up the data folder by default – as encrypted files; the key lies in it only wrapped (`key.json`) and opens only with your sign-in (password – or Touch ID on this Mac). It leaves out the assistant's program and models. The page shows the status. “Exclude” does not change Time Machine's settings but sets the “do not back up” mark on the data folder itself (common for caches, no admin rights needed). That is why the folder does not appear in Time Machine's exclusion list. Recommendation: keep it backed up.
- **Renew data key** (only on the Mac, with password): Kontor encrypts all files in the data folder with a new random key. The old one is deleted only once everything opens with the new one; if the Mac is switched off in the middle, the next sign-in finishes it. Useful if a copy of the data folder may have fallen into other hands – if someone also knows the password, change the password first, then renew. A file that does not open even with the previous key stays as it is and is named. Backups stay readable (they have their own password).
- **Reset** (only on the Mac, with password) deletes settings, planning, categories, history, the receipt index and reports, and of the assistant its saved conversations, memory, log of changes, settings and the keys for Tavily and Claude – optionally also the password, then together with the data key: setup starts with a new one. Damaged files that were put aside go with it. Receipt files, linked documents, the log and the downloaded AI models remain.
- **Uninstall** (only on the Mac, with password) removes Kontor from this Mac: the background service, Kontor's files in the data folder (settings, data, log, everything of the assistant including its program and models), the data key, Kontor's own Python, the demo, the Mac app's data and permissions and – if ticked – the program folder (if the settings are damaged, it stays). Receipts, linked documents and MoneyMoney stay untouched; so do other files in the data folder. A double click on `Uninstall.command` in the program folder does the same. The macOS permissions (automation) can only be removed by macOS itself – Kontor names the commands afterwards.
- **Log**: under **Data**, “Log and diagnostics” leads to the [log](#log).

<a id="updates"></a>
## Updates

Updating Kontor: Kontor asks GitHub for the latest version (daily, weekly or never – Settings → Updates) and installs only when you click. The update check asks `raw.githubusercontent.com` for the file `VERSION` and the changes on the main branch of the repository (default: [github.com/stecrz/Kontor](https://github.com/stecrz/Kontor)); if there is a newer version, it already downloads its archive from github.com to read it. Other servers are deliberately not possible.

**When Kontor goes online** – by itself only for this:

- this update check;
- while the AI assistant is switched on: asking for newer versions of llama.cpp and your models – with “Download automatically” Kontor downloads them too ([Setting it up](#assistant-setup));
- while you look at the balance sheet in today's purchasing power (switch “Purchasing power”): newer months of the price index from the Bundesbank ([Balance sheet](#balance-sheet));
- for the certificate of the [access from the iPhone](#iphone), which Tailscale gets.

Everything else only when you click: looking up names of securities, downloading the assistant and its models for the first time, downloading a current [Python](#python), the assistant's [internet search](#assistant-internet) (allowed once per chat). Every connection is in the [log](#log).

Before installing, the installed version reads the new files without running any of them and compares what reaches beyond the program: network connections, other programs, code loaded later, internet addresses, the sandboxes, Kontor's own Python and the check itself. It judges every finding – whatever it cannot tell for sure to be harmless counts as a risk:

- **Can be a risk**: a new way out (address, program, part of Python, detour), a loosened sandbox, a file that arrives unread or that Python loads by itself, a change of the check itself or of which [Python](#python) Kontor loads and starts.
- **Existing way changed**: Kontor uses the way already, but what goes out over it is put together differently – one entry per way, not per place in the code. Likewise, bundled in one entry, the filter that keeps your data out of internet searches: in a chat you allowed, searches go out without a click.
- **No approval needed**: rules that only get stricter (one ban more in a sandbox, one address less in a list).

If there are only findings that need no approval, it stays at one click; the page sums them up in one line. Otherwise the update waits – “!” in the menu at Settings and on the Updates tab (a click on the “!” in the menu leads straight there), under Updates one entry per finding: opened, what it can do and what to look out for, below it file and place and, folded again, the lines concerned (− removed, + new). It is installed only once you approve exactly these files (“Approve and install”, on the Mac only). The check makes a change slipped in harder; it cannot rule it out.

When installing, Kontor downloads that version as an archive from github.com, replaces the program files (files no longer part of Kontor are removed), restarts the service and reloads the page – until then a loading screen covers Kontor, after that you sign in once (with Touch ID the prompt comes right with the sign-in page); if the program folder is a git clone, Kontor fetches the version with git instead – only from the repository set – and moves forward only after reading it, to exactly what it read. Only what was read is installed. Data folder and settings remain. All steps are in the log.

When an update is there, the Updates page shows under “New in … (in German)” all changes since the installed version. Below that are always the changes by major version: a short overview of the big topics, the single versions folded below it, older major versions folded away. A major version closes the steps before it – 3.18 sums up 3.17.1 to 3.18.0; the coming one is shown as “in progress”.

In Terminal, the same line as for the [installation](#install) updates.

<a id="python"></a>
### Python

Kontor is written in Python and runs in its own, current Python: a fixed version from python.org, built by the project python-build-standalone and downloaded from its page on GitHub (about 28 MB). The installation in Terminal sets it up right away. The Mac's Python (from Apple's command line tools; version 3.9, which has had no security updates since 31 October 2025) now only starts Kontor. If Kontor still runs with the Mac's Python, you download its own under Settings → Updates → Software Kontor uses, row **Python**.

- **What is downloaded**: exactly one file whose size and checksum (SHA-256) are written in Kontor itself. If either does not fit, the file is deleted; nothing of it is run.
- **Before the switch**: Kontor unpacks the file into its program folder (`.python`), compares every unpacked file with the archive and tests the new Python with every part of Kontor – including the certificates for https and the database. Only then does it switch and restart; you sign in once. If a step fails, everything stays as it was, and the page says why.
- **Should it not start one day**: the Mac's Python still starts the service; it only hands over to Kontor's own. If Kontor does not come up with it, it goes on with the Mac's Python at once, and the page shows it (“Try again”).
- **Newer versions** come with an update of Kontor (version and checksum are written in the program). The page then shows “newer”; it is downloaded only after your click.
- **If macOS asks anew afterwards** whether Python may control MoneyMoney or – with the firewall on, for access from the iPhone – accept incoming connections: allow.

<a id="components"></a>
### Software Kontor uses

Kontor itself is free (Apache 2.0) and ships no foreign libraries. Whatever it uses beyond that is listed under Settings → Updates → **Software Kontor uses** – for each entry its name, version, licence, where it comes from and whether it runs sandboxed:

- **Python** – Kontor runs in it: Kontor's own ([Python](#python); the Python Software Foundation's licence – PSF 2.0 –, from python-build-standalone on GitHub; it includes OpenSSL and SQLite, among others, and all licence texts are in its folder) – or, as long as that is missing, the Mac's Python (part of macOS). Not sandboxed – it is Kontor itself.
- **llama.cpp** (MIT licence, from GitHub) runs the [assistant's](#assistant-safety) models, inside the macOS sandbox.
- **Models** for the assistant, for dictating and for search by meaning (from Hugging Face) – each with its file and its licence. They run only inside llama.cpp, so in the same sandbox. For a model you added yourself, its page names the licence.
- **macOS** – built-in tools Kontor calls: the Mac's Python (it starts Kontor, even when Kontor runs in its own), `openssl`, `osascript`, Swift, the sandbox, text recognition.

“Sandboxed” means: inside the macOS sandbox, without a network and without access to Kontor's data; you set the level under AI assistant. What Kontor downloads of these (its Python, llama.cpp, models) it checks by its checksum; newer builds of llama.cpp and your models it downloads by itself when [Download automatically](#assistant-setup) is on, everything else only after your click. A library that comes later will be listed here.

<a id="demo"></a>
## Demo

At the very bottom of the sign-in page, **Demo** switches the sign-in to the demo – with your password or Touch ID as always, also while the Touch ID window is already open (it then asks anew and says whether it opens the demo or your data). It is a Kontor of its own with made-up sample data: a private person over four years (a flat with a loan, a portfolio, employed until two years ago), the Muster UG founded then (two years, with a managing director's salary) and the Parkweg GbR with a property. It never sees your accounts, figures, receipts, conversations or the assistant's memory, and it does not talk to MoneyMoney.

It works with your settings: language, lock, the assistant with your model and your rights (the internet too). Almost everything works – categorising, rules, receipts, questions to the assistant, which remembers what you tell it here as well (for the demo only; it reads Excel tables, not PDFs and pictures); there are no settings and no setup in it.

From the iPhone: opened with Face ID, the demo follows what holds for that iPhone (the “Changes” tick, every change with Face ID – also a yes to internet lookups, they go out with your keys for Tavily and Claude); opened with the password, view only. Removing the iPhone ends its demo.

Locked (⌘L or after idle time) the demo stays and opens again as it was; after two hours without a sign-in, with a new password or when Kontor restarts it is gone, and the next one starts afresh. Nothing of it stays on the device or in the offline copy on the iPhone.

<a id="security"></a>
## Security

- Interface only on this Mac (`127.0.0.1`); optionally also the Tailscale address for your own devices – never on the home network or the internet. No third-party content, no telemetry.
- **Outside connections**: by itself only the update check at GitHub; while the AI assistant is switched on, asking for newer versions of llama.cpp and your models (GitHub, Hugging Face), which Kontor also downloads with “Download automatically”; while you look at the balance sheet in today's purchasing power, newer months of the price index from the Bundesbank; and the certificate of the access from the iPhone, which Tailscale gets. The first two can be switched off, nothing of yours is sent, and every connection is in the [log](#log). Everything else only when you click: looking up names of securities by ISIN, downloading llama.cpp and models for the [assistant](#assistant-safety) for the first time, downloading a current [Python](#python) (GitHub), the assistant's [internet search](#assistant-internet) (allowed once per chat).
- Sign-in with password (at least 10 characters; PBKDF2-SHA256, 600,000 rounds) or Touch ID on the Mac (needs Apple's command line tools, otherwise only the password; the dialog only appears once you switch to Kontor – never while you work elsewhere); on the iPhone with [Face ID](#iphone-devices) (one passkey per iPhone; every change from there is confirmed with Face ID) or the password. The sign-in cookie only applies to Kontor, other websites cannot trigger anything (CSRF protection, origin check). Five failed attempts lock for five minutes. A password change signs out all other devices and renews your own sign-in.
- **Lock** after idle time or with ⌘L: locked, Kontor empties the page – also in a window that is not in view right now: figures, names, side panels, notes and the conversation with the assistant do not stay in the browser. After the sign-in Kontor loads anew and shows the same page and the same area with period and level as before; filters, selection, opened rows and the side panel are as after reloading the page, a running answer of the assistant is gone, the conversation comes back if conversations are saved. Only with an input that is not saved or sent yet – a field, an open side panel, a typed question – does the page stay as it is, so that nothing is lost – under the sign-in, not to be seen and not to be reached; an open confirmation question and an open menu Kontor closes even then, a typed password it empties. What saves itself, Kontor then saves after the sign-in. What is saved already, the page does not keep. If the service does not answer just when locking, the window stays locked all the same until you sign in.
- **Data only after signing in**: all files in the data folder are encrypted (AES-256 + HMAC) with a random data key – not with your password. The key lies only wrapped in the file `key.json` in the data folder: wrapped with your password and, where the Mac can and Touch ID is switched on, with a key of the Secure Enclave that only Touch ID or the Mac's password releases. Only your sign-in releases it; after that it stays only in the service's RAM until the service ends. So after the Mac restarts or after an update you sign in once (on the Mac or from the iPhone): until then Kontor reads nothing – sync, auto bookings and the update check wait, the sign-in page says so –, afterwards they go on, also once the interface is locked again. Kontor never stores unencrypted and makes no new key while encrypted data without their key are there. The key can be renewed under Settings → Backup & reset.
- Receipts are normal files in a folder of your choice; files outside it are linked only on the Mac, and only receipt files – nothing from hidden folders, the data folder or the Library (except iCloud Drive and other cloud folders). Kontor opens linked files only as documents; programs, scripts and pages it only shows in the Finder.
- **What Kontor writes into MoneyMoney** – nothing else: (1) new bookings of the booking rules, only into offline accounts, each with the mark “#kontor-…” and never twice; (2) the category of a transaction you assign in Kontor (only if it has none there yet, or after asking) or a [rule](#categories-rules) you confirmed applies to (only if it has none) – and, if you wish, the one from before again (Categorise → Entered). If the assistant proposes either, it goes the same way after your click. Comments and receipts stay untouched: Kontor links receipts only on its side. Kontor never changes or deletes a booking, creates no transfers or direct debits and does not touch MoneyMoney's category tree or rules. If the booking rules cannot be worked out, nothing is booked; everything else goes on.
- **Only on the Mac**: who gets in and whose code runs – access and devices, password, renewing the data key, updates, everything about setting up the assistant, loading a backup, reset, uninstalling – and what opens something on the Mac itself (the whole list: [Changing from the iPhone](#iphone-devices)). From the iPhone view only by default – changes only from an added iPhone, each with Face ID.
- Historical balances: you enter the MoneyMoney password in a window of a small Kontor helper that is built from the source only for this and deleted afterwards; Kontor stores it nowhere. Meanwhile the database lies fully decrypted in RAM for a moment – this takes trust in that code. If you do not want that, leave the feature out; once read, it is not needed again.
- The Terminal (`kontor.py`) only offers what needs no data: starting and setting up the service, opening the interface, the version. Setting a new password and uninstalling work there only with the current Kontor password or Touch ID – as in the interface. Everything that shows or changes your data (sync, booking, settings, diagnostics) works only signed in, in the interface.
- The log contains no IBANs, balances, amounts, payees, purposes or passwords (for bookings only how many and of which kind, for areas and properties only identifiers). The diagnostics file also replaces account names and the user folder.
- Limit: after your sign-in the key stays in the service's RAM until the service ends – also while the interface is locked, so that sync and auto bookings go on; the Kontor password then protects access. The encryption protects the files: on the Mac as long as nobody has signed in to Kontor since the start, and every copy of the data folder (Time Machine, another user, a removed drive). A copy also contains `key.json` – it is as safe as your Kontor password. FileVault remains the basis.

<a id="hardened"></a>
### Memory protection

Kontor's programs on the Mac are signed with Apple's **Hardened Runtime**: no other program of your user can attach to them while they run, read their memory or slip libraries into them at the start – not even while Kontor is locked. It does not protect against programs that change Kontor's files (any program of your user can) or have administrator rights.

<a id="advanced"></a>
## Advanced

What goes beyond the interface: installing and removing in Terminal, the commands of the command line, where Kontor keeps its files.

<a id="install"></a>
### Install, update, remove

Installation is one line in Terminal (Applications → Utilities → Terminal); all it needs is a Mac with MoneyMoney:

```
bash <(curl -fsSL https://raw.githubusercontent.com/stecrz/Kontor/main/install.sh)
```

- It installs Apple's command line tools if they are missing (macOS asks once), downloads Kontor into the program folder `~/Applications/Kontor` (“Applications” in your home folder – no administrator rights, outside iCloud), downloads a current [Python](#python) (checked; without it: put `KONTOR_PYTHON=apple` in front), sets up the service, builds Kontor's [Mac app](#app) and opens it.
- **Your own folder**: put the path in front with `KONTOR_HOME`, e.g. `KONTOR_HOME="$HOME/Tools/Kontor" bash <(curl …)`. Not under Documents, Desktop, Downloads or in iCloud Drive: there macOS does not let a background service read without a permission of its own.
- **Move**: move the folder and run `bash install.sh` in it – that sets the service up at the new place. Settings and data are in the data folder, independent of it.
- **Update**: in Kontor under Settings → [Updates](#updates) – or the same line once more (with the same `KONTOR_HOME`); it can be repeated at any time, replaces the service and leaves data folder and settings untouched.
- **Remove** (uninstall): in Kontor under Settings → Backup & reset → Uninstall, with a double click on `Uninstall.command` in the program folder or with `python3 kontor.py uninstall [--program]` (each with the Kontor password or Touch ID). Service, settings, data, log, data key and Kontor's own Python are deleted; receipts and MoneyMoney stay (the whole list: [Backup & reset](#backup)).

Kontor shows the program folder under Settings → Backup & reset → Data. The service starts when you log in to the Mac, runs permanently and restarts after crashes (launchd, `de.kontor.service`); after every start it waits for you to sign in to Kontor. If macOS does not let it run in the background, the installation opens System Settings under General → Login Items & Extensions: switch Python on under “Allow in the Background” – it then goes on by itself.

**Command line** – `python3 ~/Applications/Kontor/kontor.py …`, only without data (everything else in the interface):

- `start` – run the service in the foreground; `open` – open the interface (the Mac app, otherwise the browser); `install` – set up the service; `version`
- `password` – set a new Kontor password (with the current one or Touch ID)
- `uninstall [--program] [--yes]` – remove Kontor, as in the interface (with the Kontor password or Touch ID)

**Data folder** `~/Library/Application Support/Kontor/` (the environment variable `KONTOR_DIR` changes it). Your data are in it only encrypted:

- `config` settings, `plan` planning, `state` history and portfolio month-end values, `categories` categories, assignments and rules, `dataset` reports, `transactions` transaction list (without counterparty's IBAN), `receipts` receipt index, `mm-history` imported historical balances, `auth` password verifier, `devices` added iPhones with their public keys (each `.json.enc`), `moneymoney-ledger.bin.enc` last state from MoneyMoney for the quick sync; of the assistant `chats/` saved conversations, `memory-…` memory and search indexes, `assistant-changes` log of changes and lookups, `assistant-web` keys for Tavily and Claude and counters.
- Not encrypted, without your data: `key.json` (the data key, only wrapped), `start.json` (what the service needs before the sign-in: port, address, certificate, language, Touch ID, lock time, offline copy), `tls/` certificate for access from the iPhone, `assistant/` llama.cpp and the assistant's model files (public files).
- <a id="log"></a>`kontor.log` – plain-text **log** (log file), one file (at most 2 MB, older entries drop out): changes, syncs, MoneyMoney calls with duration, update steps, warnings and errors – without passwords, IBANs, amounts or search terms. Every internet connection is there, without exception, as a line of its own, a failed one too: destination (host), what for (update, model download, names of securities, the assistant's search, question to Claude, price index, certificate for access from the iPhone), result, size (where known), duration – never what was searched or asked (that is in the assistant's log of changes and lookups, encrypted). Shown under Settings → Backup & reset → Data → “Log and diagnostics”, under Settings → MoneyMoney sync and at the bottom of this help's list of topics; there it can be limited to info, to warnings & errors or to **Internet** (warnings amber, errors red, connections to the internet highlighted in colour). Next to it lies `service.err.log` for crashes of the service.

<a id="troubleshooting"></a>
## Errors and problems

Error messages and problems – and what helps when something does not work:

| Message | Remedy |
|---|---|
| MoneyMoney not running / database locked | Open and unlock MoneyMoney; Kontor catches up. |
| No permission (Automation) | System Settings → Privacy & Security → Automation → python3 → switch on MoneyMoney. |
| Account not found | A rule refers to a deleted or renamed account: reassign it under Booking rules; “Check setup” shows all cases. |
| Damaged and set aside | A file in the data folder could not be read: Kontor put it beside, unchanged (`….damaged-…`), and goes on with factory settings or an empty state – without booking by itself. Remedy: load a backup. |
| Backup not loaded: part … does not have the expected form | The file was changed or does not come from Kontor; nothing was changed. |
| ✱ in the cash flow, row “Check against the balance sheet” | The month differs from the balance sheet: hovering names the reason, a click shows the bookings – mostly a counter-booking is missing, or a category is set to “Leave out”. |
| iPhone cannot open the address | Turn on access under Settings → Access; Tailscale connected on both devices? |
| No matching payment | The loan rule does not find the instalment: check the counterparty's IBAN or text and source account. Only a note for up to 35 days after “Book from”. |
| Port not usable | Another program uses the port: Settings → Access → Advanced. |
| Sync and auto bookings wait for you to sign in | After the Mac restarts or after an update, sign in to Kontor once (password or Touch ID, from the iPhone too) – then everything goes on, also when locked. |
| Kontor password forgotten | Sign in with Touch ID, then Settings → Access → Password: leave “Old password” empty, enter the new one, “Change password” – Touch ID confirms it (on the Mac only). Or in Terminal `python3 ~/Applications/Kontor/kontor.py password` – Touch ID is enough there too. Without Touch ID the data cannot be opened any more (the key is wrapped with the password only): remove the data folder, set Kontor up again and load a backup. |
| The key file is damaged / The key for the encrypted data is missing | `key.json` in the data folder is missing, damaged or does not fit the data. Kontor then creates no new key so nothing is overwritten. Restore the data folder together with `key.json` from Time Machine – or remove the data folder, set Kontor up again and load a backup. |

For support questions: [Log](#log) → “Diagnostics file (without names)”. In addition to the log it contains status and settings, account names replaced by Konto01, Konto02… – without IBANs, balances or passwords. If the interface cannot be reached: Finder → Go → Go to Folder… → `~/Library/Application Support/Kontor`, there `kontor.log` (and `service.err.log`) – they too contain no IBANs, balances or passwords.
