# Thali Kitchen Scout

> **Where should the next delivery kitchen open?** Five kitchens chosen by reach serve 84% of demand hot. Five in the busiest markets serve 62%.

Where should a food delivery kitchen open in Gurugram, so that the most homes and offices get their meal hot?

**[Open the 3D city](https://harshpaswanpro.github.io/thali-kitchen-scout/)**: Gurugram is served on a banana leaf. Click to open a kitchen, watch riders spread along real roads while the food cools, and try to beat the planner with five kitchens.

![A tour of the page](assets/tour.gif)

## The problem

Someone who opens kitchens has to choose a few areas out of hundreds, then call brokers, visit sites and report every week. A busy market looks like the obvious choice, and a circle on a map looks like its delivery area. Both can mislead: food travels on roads, some of them one-way, and it cools on the way.

This project measures the reach of a kitchen in each of 340 market blocks on the real road network. It then picks 12 areas to visit first and prepares the paperwork for the visits.

## What it found

| Kitchens | Chosen by reach | Busiest markets |
|---|---|---|
| 1 | 36% | 16% |
| 2 | 55% | 17% |
| 3 | 69% | 49% |
| 4 | 76% | 57% |
| 5 | 84% | 62% |

- Five kitchens chosen by reach serve **84%** of the demand hot. Five in the busiest markets serve 62%.
- A circle of the same average size is wrong about where: 15% of the demand inside it would get cold food. For one market in the north-east, the true reach drops from 25% to 13%.
- The quickest order for the 12 visits takes 55 minutes instead of 94 in the order of the list.

![Reach against number of kitchens](assets/kitchens.png)

The first five areas to visit:

| Rank | Area | Homes | Offices | Stayed on the list |
|---|---|---|---|---|
| 1 | Gurudwara Road | 33% | 43% | 27 of 27 |
| 2 | Civil Line Road | 32% | 45% | 27 of 27 |
| 3 | Shaheed Major Vikas Yadav Marg, Sector 31 | 30% | 47% | 27 of 27 |
| 4 | Uniworld Gardens Road | 31% | 42% | 27 of 27 |
| 5 | Old Railway Road, Sector 7 | 30% | 36% | 24 of 27 |

The last column repeats the ranking with traffic 20% slower and faster, towers of 3, 6 and 12 floors, and homes counting 50%, 70% and 90%.

## The fieldwork pack

[`reports/fieldwork_pack.xlsx`](reports/fieldwork_pack.xlsx) is made for the person on the scooter, and opens in Excel or Google Sheets:

- **Shortlist** and **Day plan**: 12 areas with map links, in three days of four stops
- **Site visits**: a score sheet with lists to pick from. The score out of 100 and the rent per square foot fill themselves
- **Broker calls**: who was called, what they offered, when to call back
- **Weekly update**: type the Monday, and it counts the week's visits, calls and best site

Rent, size, power and papers are blank on purpose. No open data has them, so they come from the visits.

## How it works

1. **Cut down.** Roads, buildings and places from Overture Maps become 1.3 MB. Businesses are only counted, never named.
2. **Build the road network.** 5,979 km of streets with one-way rules. Motorways are left out, because scooters may not use them.
3. **Work out the time.** Newton's law of cooling gives 20 minutes from 85 °C to 60 °C on a 30 °C day. Handing over, the gate and the lift take 7, which leaves 13.2 minutes for the road.
4. **Measure every market.** Up to four spots in each block are tried, because one doorway on a one-way lane can be far worse than the next. Dijkstra's method finds the quickest legal ride.
5. **Choose.** The shortlist takes the best sites at least 900 metres apart. The set of five adds the best next kitchen, then swaps while a swap still helps.
6. **Check.** 13 checks stop the run if the data or the result does not add up. The page works out every ride again in the browser, and its answers match.

## What it does not show

- **Speeds and cooling are assumptions**, in [`config.yml`](config.yml). Time a few real rides and put a thermometer in a real box before relying on the exact figures. The ranking changes much less than the percentages.
- Homes are estimated from floor space. Only 361 of the larger buildings have their floors mapped, so the rest use the typical number: 3, or 6 for apartment blocks.
- Demand is homes and offices, not orders. It says nothing about income, taste or price.
- Offices and shops south of Badshahpur are missing from the places file, so that side is undercounted.
- It does not know rents, empty shops, permits, live traffic or how many orders a kitchen can cook.

## Run it

```
pip install -e ".[dev]"
thali run                     # study the city, write the pack, chart and page (about 20 seconds)
thali place 28.4595 77.0266   # what a kitchen at one spot could reach
pytest
```

Or `docker build -t thali . && docker run thali`. Tests run on every push with Python 3.11 and 3.13.

| Folder | What is in it |
|---|---|
| `src/thali` | The study, the Excel pack and the page |
| `data` | The small extract, with [its sources](data/README.md) |
| `reports` | The Excel pack and the shortlist as CSV |
| `tests` | Small made-up networks with known answers, and checks that this page quotes the current run |

## Credits

Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), with buildings from Microsoft and Google and places from the Overture Maps Foundation. Code under the MIT licence, data under the ODbL.

Built by Harsh Paswan with AI assistance, as an independent project. It is not connected with any food company.

**[See all my projects](https://harshpaswanpro.github.io/)** in one room.
