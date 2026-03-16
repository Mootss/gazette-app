# TODO:
# cleanup this messy code
# optimize real time scraping, limit during night time, use adaptive polling
# replace all css selectors with bs4 selectors
# use lmxl for parsing instead
# remove beykaaru fastapi depedndencies
# customzie job logging
# move all asserts/tests to seperate file
# get datetime obj from dhivehi date

from fastapi import FastAPI
from bs4 import BeautifulSoup
import requests
from contextlib import asynccontextmanager
import logging
import pytz
from apscheduler.schedulers.asyncio import AsyncIOScheduler
import json
import os
import sys
from datetime import datetime
from pydantic import BaseModel, Tag

# config
scrape_frequency: int = 1 # in minutes
log: bool = True
dev: bool = False # remove this in and replace w dedicated tests
safe_startup: bool = True
BASEURL: str = "https://www.gazette.gov.mv/iulaan"

logging.basicConfig(
    format="%(levelname)s:  -  %(asctime)s  -  %(message)s",
    datefmt="%m/%d/%Y %H:%M:%S",
    level=logging.INFO,
)

# ts dont work
logger = logging.getLogger("error_logger")
logger.setLevel(logging.WARNING) 
file_handler = logging.FileHandler("errors.log", mode="a") # "a" for append mode
file_handler.setLevel(logging.WARNING)
formatter = logging.Formatter(
    "%(asctime)s - %(levelname)s - %(name)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
file_handler.setFormatter(formatter)
logger.addHandler(file_handler)

maldives_tz = pytz.timezone("Indian/Maldives")
scheduler: AsyncIOScheduler = AsyncIOScheduler(timezone=maldives_tz)

json_file: str = "last_run.json"

# TODO: move all this to a separate file

def extract_datetime(dhivehi_date_string: str) -> datetime:
    date: list = dhivehi_date_string.strip().split()
    if date[0] == "ސުންގަޑި:":

        pass


        # day = int(date[1].split("-")[0])
        # month = int(date[1].split("-")[1])
        # year = int(date[1].split("-")[2]) + 579 # convert to gregorian
        # hour = int(date[2].split(":")[0])
        # minute = int(date[2].split(":")[1])
        # return datetime(year, month, day, hour, minute, tzinfo=maldives_tz)

def load_data() -> dict:
    if not os.path.exists(json_file):
        logging.error("could not load json file")
        sys.exit(1)
    
    with open(json_file, "r") as f:
        return json.load(f)

def save_data(data: dict) -> None:
    with open(json_file, "w") as f:
        json.dump(data, f, indent=4)

def log_iulaan_update(update: str) -> None:
    with open("iulaan_updates.txt", "a") as file:
        file.write(f"{update}\n")

last_run: dict = load_data()
logging.info(f"Loaded last_run data | {last_run}")

iulaan_type_map = {} #TODO
scrape_count: int = 0

class Iulaan(BaseModel):
    id: int
    title: str
    url: str = f"https://www.gazette.gov.mv/iulaan/{str(id)}"
    office: str
    type: str
    date_posted: list[str] # datetime obj ?
    due_date: list[str] 

async def scrape_iulaans(page_count: int = 1, query: str = "") -> tuple[int, list]:
    iulaan_list = []
    # can abstract to fetch/get func later?
    try:    
        page: requests.Response = requests.get(f"{BASEURL}?page={int(page_count)}&q={str(query)}")
        # assert not dev and page, "GET request to gazette failed"
        logging.error(f"GET request to gazette failed: {page.status_code}") if not page else None
        
        if page.status_code >= 400 and page.status_code <= 499:
            logging.error(f"Client error: {page.status_code}")
            return {}

        elif page.status_code >= 500 and page.status_code <= 599:
            logging.error(f"Server error: {page.status_code}")
            return {}

    except requests.exceptions.RequestException as e:
        logging.error(f"Request failed: {e}")
        return {}
    
    except TypeError as e:
        logging.error(f"Type error: {e}")
        return {}
    # https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status#client_error_responses

    soup = BeautifulSoup(page.text, "html.parser")

    main_wrapper: Tag = soup.select_one("#gazette-main-wrapper")
    iulaan_count: int = int(main_wrapper.select_one(".iulaan-type-title").get_text().split(" ")[1])
    
    assert not dev and iulaan_count, "could not get iulaan_count"
    assert not dev and isinstance(iulaan_count, int), "iulaan_count is not int"

    # TODO: err check for if count exists
    iulaans: list = main_wrapper.select(".items-list .items")

    # TODO: list comprehendsion for this?
    for iulaan in iulaans:
        # print(iulaan.prettify())
        # print("-----")
        # FEAT: can reduce fields, store office url seprately with map
        # print(iulaan.select_one("a.iulaan-title")["href"].split("/")[-1]) # id
        # print(iulaan.select_one("a.iulaan-title").get_text().strip()) # title
        # print(iulaan.select_one("a.iulaan-title")["href"]) # url
        # print(iulaan.select_one("a.iulaan-office").get_text().strip()) # office
        # print(iulaan.select_one("a.iulaan-type").get_text().strip()) # type
        # print(iulaan.select("div.info")[0].get_text().strip().split()) # date posted
        # print(iulaan.select("div.info")[1].get_text().strip().split()) # due date
        # print(iulaan.select("div.info")[1].get_text().strip().split()) # list

        iulaan_list.append(Iulaan(
            id = int(iulaan.select_one("a.iulaan-title")["href"].split("/")[-1]),
            title = iulaan.select_one("a.iulaan-title").get_text().strip(),
            url = iulaan.select_one("a.iulaan-title")["href"],
            office = iulaan.select_one("a.iulaan-office").get_text().strip(),
            type = iulaan.select_one("a.iulaan-type").get_text().strip(),
            date_posted = iulaan.select("div.info")[0].get_text().strip().split(),
            due_date = iulaan.select("div.info")[1].get_text().strip().split(),
        ))

    # logging.info(f"🔵 Scrapped iulaans: {page.status_code} | iulaan count: ({iulaan_count}) | Page count: {page_count}")
    return (
        iulaan_count,
        iulaan_list
    )

@scheduler.scheduled_job("interval", minutes=scrape_frequency)
async def update_iulaans() -> None:
    iulaan_count, iulaans = await scrape_iulaans(page_count=1, query="") # here query multiple words??
    
    if iulaan_count > last_run["iulaan_count"]:
        number_of_new_iulaans: int = iulaan_count - last_run["iulaan_count"]

        last_run["scrape_time"] = datetime.now(maldives_tz).strftime("%Y-%m-%d %H:%M:%S")
        last_run["iulaan_id"] = iulaans[0].id
        last_run["iulaan_count"] = iulaan_count
        logging.info(f"🟢 New iulaans found! Total count: {iulaan_count}\n")
        
        save_data(last_run)
        log_iulaan_update(f"scrape-time:{last_run["scrape_time"]} new-iulaans-found:{number_of_new_iulaans} total-iulaan-count:{iulaan_count} latest-iulaan-ID:{iulaans[0].id}")
    else:
        logging.info(f"🔵 No new iulaans found (iulaan count: {iulaan_count})")

@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        if scrape_count == 0: logging.info("🔵 Running test scrape...")
        iulaan_count, iulaans = await scrape_iulaans()
        if not iulaan_count or not iulaans:
            raise Exception("Test scrape returned no data")
        logging.info("🟢 Test scrape successful") # initial gazette scrape on start up just to make sure everything works

    except Exception as e:
        logging.error(f"Test scrape failed: {e}")
        # sys.exit(1)

    now = datetime.now(maldives_tz)
    last_run_servertime = datetime.strptime(last_run["server_time"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=maldives_tz)
    last_run["server_time"] = now.strftime("%Y-%m-%d %H:%M:%S")
    save_data(last_run)
    
    log_iulaan_update(f"server-started-at:{last_run["server_time"].split()[0]}/{last_run["server_time"].split()[1]} scrape_frequency:{scrape_frequency}")
    
    logging.info(f"🔵 Time passed since last run: {now - last_run_servertime} | Server time now: {last_run["server_time"]} |")
    
    scheduler.start()
    yield
    scheduler.shutdown()

app = FastAPI(lifespan=lifespan)

@app.get("/")
async def read_root():
    return {"haro": "za warudo"}

@app.get("/iulaan")
async def get_iulaan():
    iulaan_list: list = await scrape_iulaans()
    return {
        "iulaan_list": iulaan_list
    }


# uvicorn main:app --reload