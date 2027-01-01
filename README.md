# Ottawa 311

What do people in Ottawa ask the city to fix, and how long does it take? This project loads 732,542 service requests from 2025 and 2026 into PostgreSQL and answers that with SQL.

## What I found

**Most closing dates in the city's file can't be used to measure speed.** On nine days in May 2026, 167,124 requests were closed: 10 to 33 times more than a typical day. The first day closed requests that had been open for about 478 days, the next day slightly newer ones, and so on, right through a weekend.

The file doesn't say why. It looks like a backlog being cleared in date order. Either way, a simple average says roads requests take 198.5 days, and that number means nothing: 70% of them were closed on those nine days. So the queries mark those dates, and say "unknown" when a department has too many of them.

## Tables

| Table | One row is |
|---|---|
| `city.request` | one service request |
| `city.service` | something you can ask for, in English and French |
| `city.department` | the part of the city that handles it |
| `city.ward` | one of the 24 wards |
| `city.channel` | how the request arrived: web, phone, in person |
| `city.load_run`, `city.rejected_row` | what each load did, and any row it couldn't use |

The database checks the rules itself. For example, a request can't be closed before it was opened, and an open one can't have a closing date.

## Speed

Measured on my laptop with `python -m src.speed`: the middle of 15 runs, with the data already in memory.

| Question | Before | After | What changed |
|---|---|---|---|
| 20 newest open requests in a ward | 48 ms | 0.3 ms | An index of open requests only, already in order |
| Last 30 days by department | 196 ms | 62 ms | An index on the opened date |
| Potholes by month | 60 ms | 32 ms | An index that holds both columns the question needs |
| Time to close by department | 4.1 s | under 0.1 ms | No index can help, so the answer is stored at each load |

The first one is about 170 times faster because PostgreSQL reads 84 pages instead of 6,763. The cost: each new index takes disk space and has to be updated on every load. The stored answer is only as fresh as the last load, which is fine for data that changes once a day.

## Search by meaning

Nobody types "Road Maintenance - Operations General Dead Animals". They type "dead raccoon on the road". So a language model turns each of the 865 service names into numbers that stand for its meaning, and pgvector finds the closest ones.

```
> python -m src.search "dead raccoon on the road"
0.60  Road Maintenance - Operations General Dead Animals  (Roads and Transportation)
```

The test is 50 everyday searches, with their right answers written down before the first run. I used 20 to choose a method and kept 30 aside for one final score:

| Method | Right first | Right in the top 5 |
|---|---|---|
| Matching words | 8 of 30 | 14 of 30 |
| Meaning, small model (MiniLM) | 14 | 22 |
| **Meaning, larger model (BGE)** | **17** | **23** |
| Words and meaning together (BGE) | 13 | 22 |

- **Mixing both made it worse.** The names are only a few words long, so one shared word like "road" pulls in wrong answers.
- **It still misses 7 of 30.** "People sleeping in tents in the park" doesn't find "Encampments". So a page should show five choices, not pick one.
- **The test is small, and its searches are made up.** Real ones from residents would be better.
- **There is no vector index, on purpose.** Comparing all 865 takes about 16 ms and never misses the closest match.

If new data brings new services, run `python -m src.search --index`. It only prepares the new ones.

## Decisions

- **Loading is safe to repeat.** Rows are added, updated or left alone, never doubled. Each file loads completely or not at all.
- **No row goes missing.** Added, updated, unchanged and rejected must add up to the rows read, or the load fails.
- **Less personal detail.** Street addresses are left out, and map points are rounded to about 100 metres.
- **Changes run once.** The files in `sql` are numbered, and the database remembers which ones it has.
- **Two logins.** One builds and loads. The other can only read, and it's the one a website should use.

## Run it

Download the two files from [Open Ottawa](https://open.ottawa.ca) as `data/requests_2025.csv` and `data/requests_2026.csv`. Then pick one way.

### With Docker

Needs only Docker. Make a file named `.env` in this folder with two passwords of your own, using letters, numbers and dashes:

```
OTTAWA_OWNER_PW=choose-one
OTTAWA_READER_PW=choose-another
```

Then start it:

```
docker compose up -d --build
```

This starts PostgreSQL, creates the tables and loads both files, which took about two minutes on my laptop. `docker compose logs -f app` shows the result. Then ask it something:

```
docker compose exec db psql -U postgres -d ottawa311 -c "SELECT count(*) FROM city.request"
```

The `app` container stops when the load is done; the database keeps running. `docker compose down` stops it and keeps the data. The search by meaning isn't included here, because its packages are very large.

### Without Docker

Needs PostgreSQL 18 with pgvector, and Python 3.12. This one includes the search.

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
```

The queries are in `sql/queries`. To run the tests again: `.venv\Scripts\python -m pytest`

The city replaces its files every day, so newer copies will give different numbers.

## Data

Contains information licensed under the Open Government Licence – City of Ottawa. Files downloaded on 29 December 2026.
