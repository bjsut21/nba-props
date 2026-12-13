# NBA Prop Projections

Pulls NBA player stats every day, projects points, rebounds, assists and threes, and compares them to the prop lines you enter.

## Files
- `src/update.py`: fetches stats, makes projections, writes `docs/data.json`
- `lines.csv`: the prop lines you enter (columns: player, stat, line, over_odds, under_odds). Stats must be PTS, REB, AST or FG3M.
- `docs/index.html`: the web page that displays the results
- `.github/workflows/daily.yml`: runs the update every day on GitHub, even when your computer is off

## One-time setup (about 10 minutes)
1. Create a GitHub account if you don't have one, then create a new **public** repository (named `nba-props`, for example).
2. Upload everything in this folder to the repository.
3. In the repository, go to **Settings → Pages**, choose "Deploy from a branch", select `main` and the `/docs` folder, then save. Your page will be at `https://YOUR-USERNAME.github.io/nba-props/`.
4. Go to **Actions → Daily NBA prop update → Run workflow** to run it once and check it works.

## Updating the lines
Edit `lines.csv` on GitHub (or on your computer, then push), add one row per prop, and the next run will pick it up. Example row:

    Player Name,PTS,24.5,-115,-105

Player names must match the NBA.com spelling exactly.

## Running it on your computer
    pip install -r requirements.txt
    python src/update.py

Then open `docs/index.html` in a browser (through a local web server, e.g. `python -m http.server` inside `docs/`, so the page can load `data.json`).

## Known limits
- The NBA.com stats source can change or rate-limit requests. If a run fails, check the Actions log.
- The schedule runs at around 3:30am Adelaide time. GitHub sometimes delays scheduled jobs by a few minutes.
- No sportsbook odds feed is included, so lines must be entered by hand.
