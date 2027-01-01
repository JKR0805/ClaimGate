# Plan for the demo

**Status: the page is built** and open at <https://jkr0805.github.io/ClaimGate/demo/>. Step 5, a try by somebody who
doesn't know the project, is still to do. It was checked in Edge and Chrome,
which use the same engine, and not in Firefox or Safari. There is no screen recording.

## What it should show

One page that lets a visitor understand ClaimGate in two minutes: a model reads the receipt, fixed rules decide, and doubtful
claims go to a person.

## Recommended: a static page with recorded results

- **No server, no key, no GPU, no cost.** It can run on GitHub Pages, straight from this repository.
- **No uploads.** `PLAN.md` allows a public demo only with CORD samples. This also rules out abuse and private receipts.
- It shows the stored answers of the real model and the decisions of the real rules. The page says that they are recorded.

## The six examples

| # | Example | What happens |
|---|---|---|
| 1 | A valid claim, read correctly | Paid |
| 2 | The same photo sent again | Rejected |
| 3 | A claim above the receipt's total | A person |
| 4 | One wrong letter in an item's name | A person, although the claim is valid |
| 5 | The receipt of `cord-test-0043`, in version 1 and version 2 | A claim made from the misread label asks for 16,500,000. Version 1 pays it. In version 2 it goes to a person, and a claim for 165,000 is paid |
| 6 | A forbidden item called harmless | Gets past the rules, if the agent is used |

Examples 4 and 6 show what still goes wrong. A demo with only successes would mislead.

For each one: the photo, what the model read, the claim, each rule with its result, and the decision in one sentence. Below
them stands the chart from the report.

## Steps

| # | Task | Done when |
|---|---|---|
| 1 | Choose six receipts. Look at each photo for names, card numbers and phone numbers | All six are safe to show |
| 2 | A script writes the six examples to one data file, from the stored readings and the real engine | A test compares the file with the engine |
| 3 | One HTML page that reads the file, usable on a phone and with a keyboard | It opens without errors in two browsers |
| 4 | Credit CORD (CC BY 4.0) and say what is made up | Visible without scrolling past the examples |
| 5 | Somebody who doesn't know the project tries it | They can say why example 4 wasn't paid |
| 6 | Turn on GitHub Pages and link it from the README | The link works when signed out |

The six photos are in `docs/demo/photos/`, cropped and made smaller. The licence allows that with credit.

## Also possible

- **A two-minute screen recording** of the real service on a laptop, with the reviewer page. It shows that the service runs, which
  a static page can't. It needs the trained model and a GPU, and it can be added later.
- **A live demo with uploads: not recommended.** It needs a paid GPU, and strangers would upload real receipts.

## Decided

The page comes first, and six CORD photos may be added to the repository. A recording can follow later.
