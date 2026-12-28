<!-- type: how-to -->
# Screen inputs in your browser

Decide which inputs to try in your demand forecast without installing anything.

Open <https://adamkrysztopa.github.io/dependence-forecastability/>. Paste a table with your sales and the inputs you’re considering. Say when each input is known. For every input it can test, the page gives you a verdict (Use, Use with caution, Borderline, or Exclude) and explains why. Your browser tab runs the same open-source Python package you’d get with `pip install dependence-forecastability`.

Run the screen before you build your forecast. It won’t make a forecast, tell you how well one will perform, or establish cause and effect.

To see how it works, select **Try the example**. The page loads a made-up table with seven inputs and starts the screen.

## Before you start

Here’s what you’ll need.

- **One table** with column names in the first row and one row per period, oldest first.
- **One column to forecast**, such as daily sales, and at least one input next to it. Use numbers in both columns. For yes/no inputs, use 1 and 0.
- **Enough history.** With the default settings, you need 170 rows to look back the full 40 rows. With less history, the page tells you how far back it can look. To forecast up to 7 rows ahead, you need at least 85 rows. With fewer than 519 rows, the screen can’t always measure how much signal remains after allowing for sales in between when it looks far back.
- **One product or shop at a time.** If you stack several in a table with a date column, the page will reject the table when dates repeat or go backwards.

Put each value in the row for the period it describes, even if it was published later. Enter any publication delays in step 2.

## 1. Your table

**To paste from Excel**, copy the cells, including the column names. Press Ctrl+V anywhere on the page, or Cmd+V on a Mac.

**To use a CSV file**, select **Open a CSV file** or drop the file on the page. Commas, semicolons, or tabs can separate the columns.

Check the numbers in the preview of the first few rows. The page recognises decimal points and commas, spaces between thousands, and percent and currency signs. If a number such as `1,234` could mean two things and the other cells don’t resolve it, the page stops and asks you to change the format. If your pasted table ends with empty rows, the page tells you how many it skipped.

A date column is optional. If you include one, dates must be in order and evenly spaced. Otherwise the page assumes the rows are evenly spaced. Dates can include a time and an optional UTC offset, as in `2025-03-01 12:00+01:00`.

### What the page does not accept

| In the table | What happens | What to do |
| --- | --- | --- |
| An Excel workbook (`.xlsx` or `.xls`) | The page can’t open it | Copy and paste the cells, or save the sheet as a CSV file |
| An empty cell or `NA` in the column to forecast | The page stops and points to the first row with a missing value | Fill in the value |
| An empty cell or `NA` in an input | The page skips that input and tests the others | Fill in the value |
| A gap, a repeated date, or dates out of order | The page rejects the table and points to the row | Add the missing rows or sort the table. If you deliberately left out days such as weekends, remove the date column |
| Text in a column | The page skips the column | Replace the text with numbers to test the column |
| The same value in every row | The page skips a constant input. If the column to forecast is constant, the whole screen stops | Leave the column out or add more history |

The page never fills in missing values or drops rows because a value is missing. Only you can tell whether a blank means sales were zero or the figure is missing.

## 2. What you forecast and when each input is known

1. Choose the **column to forecast**. The page selects the first column of numbers by default.
2. Enter **how far ahead** you forecast, in rows. If each row represents a day and you plan a week ahead, enter 7.
3. Choose when you know the actual value of each input.

The third choice matters most. You can only use information you have when you make the forecast. The page can’t tell from the numbers alone when each input becomes available.

| Option | Choose it when | Example |
| --- | --- | --- |
| **Known in advance** | The value is already fixed for the period you’re forecasting | A promotion calendar |
| **Only as a forecast** | When you make your demand forecast, you only have a forecast of the input | Next week’s temperature |
| **Only past values** | You learn the value at the end of the period it describes | Visits to your web shop |
| **Published late** | The value arrives after the period ends. Enter the delay in rows | A supplier report that arrives 3 days later |

Every input starts as **Only past values**. If you know an input in advance and keep that setting, the page ignores its most recent values. Choose **Do not test** to leave out a column.

The bar next to each input shows when you know its value. Solid sections show where you have the actual value. Hatched sections show where you have only a forecast.

### Only as a forecast

The screen tests only the actual values you’d know when making your forecast. To find the latest value it can test, start at the row you’re forecasting and count back as many rows as you forecast ahead. The screen can’t tell you how good a forecast of the input would be.

An input that affects sales on the same day can get "Exclude" even if a good forecast of that input would help. For example, in a public bike-sharing dataset, temperature had a correlation of 0.63 with daily rentals and still got "Exclude". The daily totals come from 24-row blocks of the hourly file in the repository. The hourly series itself gives about 0.40.

You can also try the same input once with **Known in advance**. This shows the best case, as if the forecast of the input were perfect. **Only as a forecast** tests only the actual values from at least as many rows back as you forecast ahead. Neither setting evaluates your own forecast of the input. To find out how much that forecast helps, run a back-test.

### Run the screen

Select **Screen the inputs**.

## What the page changes before it answers

Look under **What was checked and changed** to see what the page found and how it handled your table.

### Slow trends

Two unrelated columns can look related just because both grow over time. The page compares each value with a moving average of its own column, including the current row. It uses either the ratio or the difference, depending on the column. By default, the average covers 80 rows. The first 79 rows count only towards the average.

The page always makes this comparison for the column you forecast. It leaves inputs with 12 or fewer distinct values, such as yes/no inputs, unchanged.

**To turn this off,** clear **Remove slow trends before testing** in step 2 and screen the inputs again. Do this if you’ve already removed the trend. With the option off, you need only 91 rows instead of 170 to look back the full 40 rows. If your columns rise or fall over time, unrelated inputs can then pass.

Weekly and yearly patterns remain. An input that follows the same calendar as sales can still pass without helping your forecast.

### Repeated values

Sales often repeat because they’re usually whole numbers. The test assumes values don’t repeat, so without a correction too many unrelated inputs pass. If values still repeat after trend removal, the page adds or subtracts a small random amount in each row of the column you forecast. For whole numbers, the change is usually at most 0.5 with trend removal off. The same table and settings give the same random amounts and the same result every time. The page makes no such adjustment to the inputs.

### Largest lag

A lag is the number of rows between an input value and the sales figure you compare it with. The page looks back 40 rows. If you forecast further ahead, it looks back that many rows instead. You can change this under **Advanced**. You can look back or forecast ahead by up to 400 rows. If your table is too short, the page reduces the largest lag and tells you.

## 3. Verdicts

| Verdict | What it means | What to do |
| --- | --- | --- |
| **Use** | You know the input in time and the screen found a signal. When the verdict relied on allowing for sales in between, at least 30% of the signal remained | Try it in your forecast |
| **Use with caution** | The screen found a signal, but you only have a forecast of the input, many sales figures are zero, or there’s too little history to compare | Check the reason before you try it |
| **Borderline** | 10% to under 30% of the signal remains after allowing for sales in between | Keep the input only if it improves your back-test results |
| **Exclude** | The screen found no usable signal. The input arrives too late, the pattern could be due to chance, or less than 10% of the signal remains after allowing for sales in between | Leave it out for now |

"Sales in between" means sales in the rows after the input’s row and before the row you forecast.

**"Exclude" means the screen found no usable signal.** An input can still have an effect. It may arrive too late, the effect may be small, or you may have too little history to detect it.

The **Signal by lag** strip shows where the screen found a signal. The past is on the left and the period you forecast is on the right. Hatching marks values you wouldn’t know in time.

Open **Details** to see the numbers behind a verdict. The share of the signal left after allowing for sales in between is based on a linear approximation to conditional mutual information. It doesn’t tell you whether your forecast will improve.

### Compare with correlation

**Correlation against verdict** ranks inputs by the strength of their correlation with the column you forecast. It compares values in the same row of your original table, before any changes. This is the correlation Excel would show. Each row also shows the reason for its verdict.

The built-in example shows two reasons why the verdict can differ from what you’d expect from correlation.

- **High correlation and an "Exclude" verdict.** `filters_invoiced` has a correlation of 0.98 with demand. It repeats past demand figures you already have when you make the forecast.
- **Low correlation and a "Use" verdict.** `units_commissioned` has a correlation of 0.02. Its effect shows up 12 days later, so comparing values in the same row misses it.

## What the page can miss

We tested the screen on made-up tables with a known yes/no input set to yes on 15% of days. The screen looked back 0 to 14 days.

| Size of the effect | Found in |
| --- | --- |
| About two thirds of the usual spread in sales (+8, with a standard deviation of about 12) | 19 of 40 tables with whole-number sales and 20 of 40 with continuous values |
| Larger (+14) | 40 of 40 for both |
| 60% more sales for a product that sells about 2 units a day | 10 of 40 |

In these tests, the screen missed about half the moderate effects and three in four sales increases for slow sellers. The page looks further back by default, so your results may differ.

A few other limits matter when you read the verdicts.

- The screen tests one input at a time. Two inputs that carry the same information can both get "Use".
- The more inputs you test, the more likely an unrelated one is to pass. The test is set to let about one unrelated input in a hundred pass.
- If many of your sales figures are zero, the highest verdict an input can get is "Use with caution".
- The verdicts depend on the availability settings you chose in step 2.
- When you forecast more than one row ahead, an input with a useful signal can get "Borderline" or "Exclude" because the check allows for sales you won’t know yet.
- With the page set to 7 rows ahead, an input whose effect on sales began 6 rows later and lingered got "Exclude" in 15 of 20 made-up tables, "Borderline" in 4 and "Use" in 1, although a simple model made better forecasts with it than without it in all 20.
- With the page set to 7 rows ahead, a noisy copy of sales that followed a weekly pattern got "Use" in all 10 made-up tables, even though it added nothing to what the planner already knew.

**About the example.** The seven verdicts match the known answers for this made-up table. That’s just one example. We tried eight other versions of the table, and the verdict for `filters_invoiced` matched the known answer in five.

## Your data stays in the browser

Your table is never uploaded. The first time you paste a table, open a file, or start the example, the page downloads the analysis engine. In our test without compression, the browser downloaded 0.17 MB before the first click and 42.82 MB in total by the end of the example. In a test with an in-memory browser cache, each worker downloaded the largest files separately, bringing the total to about 90 MB. Real private windows may behave differently. After the download, the page runs the analysis in your browser tab. The page sets no cookies and doesn’t store your table. Closing the tab clears the table.

You can check what your browser sends.

1. Open the page, then open the developer tools. Press F12 in most browsers or Cmd+Option+I on a Mac.
2. Go to the **Network** panel and reload the page.
3. Paste a table and screen it.
4. Check the list of requests. Each one goes to `adamkrysztopa.github.io` and uses `GET` to fetch a file for the page or the engine. None contains your data. Entries starting with `blob:` or `data:` stay in the browser.

The page tells your browser to block connections to any other address, including connections from the analysis engine. The site’s tests check this in all three browser engines listed below.

GitHub Pages hosts the page. GitHub can see that your browser requested it. It can’t see what you pasted.

## Browsers, memory, and time

| Browser engine | What the automated tests cover |
| --- | --- |
| Chromium, used by Chrome and Edge | The example, pasting a table, dropping a CSV file, choosing when inputs are known, turning trend removal on and off, keyboard use, a narrow screen, comparison with Python, and privacy |
| Firefox | A complete run from table to verdicts and a privacy check |
| WebKit, used by Safari | A complete run from table to verdicts and a privacy check |

We run all browser tests in Chromium. The privacy tests and a full run from table to verdicts also passed in Firefox and WebKit. The tests run on a computer. We haven’t tested phones or tablets.

The page uses up to three workers at a time. In Chromium, the tab used up to 1.74 GB of memory during the run and 1.05 GB afterwards. If your browser reports 4 GB of memory or less, the page uses one worker and takes longer. If the engine stops, close other tabs or test fewer inputs.

From start to final verdict, the built-in example took 32.3 s with three workers and 60.5 s with one. Each time is the median of three runs in headless Chromium on an Apple M4 Pro with 12 cores. The load average was 4.9 before the runs. On a GitHub-hosted Ubuntu runner with 4 vCPUs (Intel Xeon 6975P-C), in headless Chromium 161, the example took 57.0 s with three workers and 99.1 s with one. These are also medians of three runs from a cold start. The files were on the same computer, so allow extra time for the download. Your run time depends on your computer and the number of rows and inputs.

## Keep or repeat the result

- **Download the checklist** saves the verdicts, reasons, and changes as a Markdown text file.
- **Download the result** saves all the numbers as JSON.
- **Download the table as read** saves the columns you selected for screening in `screened_table.csv`. The file contains the numbers as the page read them.
- **Copy the Python call** copies the code to read `screened_table.csv` and repeat the screen in Python.

Once you’ve copied the Python call, follow these steps.

1. Install version 0.7.0 or later with `pip install "dependence-forecastability>=0.7.0"`.
2. Select **Download the table as read**. Save `screened_table.csv` in the folder where you’ll run the code.
3. Run the copied code. It prints one row per input.

The code includes your column names and settings for the inputs tested. Your data stays in the CSV file. The numbers may differ slightly from those on the page because computers can round them differently.

The same steps work for the built-in example.

## Related pages

- [Screen candidate drivers](screen_candidate_drivers.md) covers the same screen in Python and all its settings.
- [Estimator notes](../reference/estimator_notes.md) covers the calculations and their limits.
