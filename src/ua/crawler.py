import datetime
import logging
from typing import Iterator, List, Optional, Tuple

import requests
from bs4 import BeautifulSoup

from src import constants as c
from src.base import RequestsBasedAirlineCrawler
from src.constants import Airline, CabinClass
from src.exceptions import LiveCheckerException
from src.schema import CashFee, Flight, FlightSegment
from src.ua.constants import CabinClassZenrowsCodeMapping
from src.utils import (
    convert_k_to_float,
    extract_currency_and_amount,
    extract_digits,
    parse_time,
)

logger = logging.getLogger(__name__)


class UnitedAirlineCrawler(RequestsBasedAirlineCrawler):
    AIRLINE = Airline.UnitedAirline

    @staticmethod
    def extract_points(flight_data, cabin_class: CabinClass) -> Optional[Tuple[float, CashFee]]:
        pricing_data = flight_data.find_all("div", class_="app-components-Shopping-PriceCard-styles__top--W4RTY")
        for data in pricing_data:
            cabin_title = data.find(
                "div",
                class_="app-components-Shopping-PriceCard-styles__cabinTitle--ikjUl "
                "app-components-Shopping-PriceCard-styles__mobViewOnly--SJl_L",
            ).text.strip()
            cabin_class_code = CabinClassZenrowsCodeMapping[cabin_class]
            if cabin_class_code == cabin_title:
                miles_cost_str = data.find(
                    "div", class_="app-components-Shopping-Miles-styles__fontStyle--U52XW"
                ).text.strip()
                points = convert_k_to_float(miles_cost_str)

                tax_cost_str = (
                    data.find("div", class_="app-components-Shopping-PriceCard-styles__moneyContainer--KK_oN")
                    .find_all("span")[1]
                    .text.strip()
                )
                currency, amount = extract_currency_and_amount(tax_cost_str)
                return points, CashFee(currency=currency, amount=amount)

    def _run(
        self,
        origin: str,
        destination: str,
        departure_date: datetime.date,
        cabin_class: CabinClass = CabinClass.Economy,
    ) -> Iterator[Flight]:
        try:
            url = (
                f"https://www.united.com/en/us/fsr/choose-flights?f={origin}&t={destination}&"
                f"d={departure_date.isoformat()}&tt=1&at=1&sc=7&px=1&taxng=1&newHP=True&clm=7&st=bestmatches&tqp=A"
            )

            # TODO: Need to update the params so that it returns asap when UA does not support route
            params = {
                "url": url,
                "apikey": c.ZENROWS_API_KEY,
                "js_render": "true",
                "antibot": "true",
                "wait_for": "#flightResults-content",
                "js_instructions": """
                [{"evaluate":"const buttons = document.querySelectorAll('.atm-c-btn.atm-c-btn--link.atm-c-btn--small');
                buttons.forEach(button => {if (button.getAttribute('aria-label') === 'Details') {button.click();}});"},
                {"wait":5000}]""",
                "premium_proxy": "true",
                "block_resources": "image,media,font",
            }
            logger.info("Making Zenrows calls...")
            response = requests.get("https://api.zenrows.com/v1/", params=params)
            logger.info("Got Zenrows response...")
            content = response.content
            soup = BeautifulSoup(content, "lxml")

            flight_cards = soup.find_all("div", class_="app-components-Shopping-GridItem-styles__flightRow--QbVXL")

            logger.info(f"Found {len(flight_cards)} flights...")
            for index, flight_data in enumerate(flight_cards):
                logger.info(f"Parsing {index + 1}th flight...")
                points_and_cash = self.extract_points(flight_data, cabin_class)
                if points_and_cash is None:
                    continue

                logger.info(f"{index + 1}th flight has prices and cash...")
                points, cash_fee = points_and_cash
                segments: List[FlightSegment] = []

                flight_details_data = flight_data.find(
                    "div", class_="app-components-Shopping-FlightDetailCard-styles__flightDetails--dXkgx"
                )
                flight_legs = flight_details_data.find_all(
                    "div", class_="app-components-Shopping-FlightDetailCard-styles__detailflightInfo--bzsXK"
                )
                segment_departure_date = departure_date

                for leg in flight_legs:
                    origin_airport_code = (
                        leg.find(
                            "div",
                            class_="app-components-Shopping-FlightInfoBlock-styles__airport--JNzMu "
                            "app-components-Shopping-FlightInfoBlock-styles__departAirport--bcJF7",
                        )
                        .find("span")
                        .text.strip()
                    )
                    dest_airport_code = (
                        leg.find(
                            "div",
                            class_="app-components-Shopping-FlightInfoBlock-styles__airport--JNzMu "
                            "app-components-Shopping-FlightInfoBlock-styles__arrivalAirport--F8nWH",
                        )
                        .find("span")
                        .text.strip()
                    )
                    leg_duration = (
                        leg.find("div", class_="app-components-Shopping-FlightInfoBlock-styles__dividerText--Gwk7g")
                        .find("span")
                        .text.strip()
                    )
                    leg_duration = f'PT{leg_duration.replace(", ", "")}'

                    times = leg.find_all("span", class_="app-components-Shopping-FlightInfoBlock-styles__time--CaNGp")
                    departure_time = parse_time(times[0].text.strip(), "%I:%M %p")
                    arrival_time = parse_time(times[1].text.strip(), "%I:%M %p")

                    flight_no_carrier = leg.find(
                        "div", class_="app-components-Shopping-FlightDetailCard-styles__aircraftInfo--QbI6w"
                    ).text.strip()

                    segment_flight_number = flight_no_carrier.split("(")[0].strip()
                    aircraft = flight_no_carrier.split("(", 2)[1]
                    segment_aircraft = aircraft.replace(")", "")

                    arrival_date_data = leg.find(
                        "ul",
                        {
                            "class": "app-components-Shopping-FlightDetailCard-styles__detailItemGrid--cs2Su",
                            "aria-label": "advisories",
                        },
                    )
                    if arrival_date_data:
                        arrival_dates = [
                            ele.text for ele in arrival_date_data.find_all("span") if "arrival" in ele.text
                        ]
                        if arrival_dates:
                            day_delta = int(extract_digits(arrival_dates[0]))
                            segment_arrival_date = segment_departure_date + datetime.timedelta(days=day_delta)
                        else:
                            segment_arrival_date = segment_departure_date
                    else:
                        segment_arrival_date = segment_departure_date

                    segments.append(
                        FlightSegment(
                            origin=origin_airport_code,
                            destination=dest_airport_code,
                            departure_date=segment_departure_date.isoformat(),
                            departure_time=departure_time,
                            departure_timezone="",
                            arrival_date=segment_arrival_date.isoformat(),
                            arrival_time=arrival_time,
                            arrival_timezone="",
                            aircraft=segment_aircraft,
                            flight_number=segment_flight_number,
                            carrier="",
                            duration=leg_duration,
                        )
                    )
                    segment_departure_date = segment_arrival_date

                yield Flight(
                    origin=origin,
                    destination=destination,
                    cabin_class=cabin_class.value,
                    airline_cabin_class=CabinClassZenrowsCodeMapping[cabin_class],
                    points=points,
                    cash_fee=cash_fee,
                    segments=segments,
                )

        except (LiveCheckerException, Exception) as e:
            raise e


if __name__ == "__main__":
    import json
    import time
    from dataclasses import asdict

    def run(origin, destination, cabin_class):
        start_time = time.perf_counter()

        crawler = UnitedAirlineCrawler()
        departure_date = datetime.date.today() + datetime.timedelta(days=14)
        flights = list(
            crawler.run(
                origin=origin,
                destination=destination,
                departure_date=departure_date,
                cabin_class=cabin_class,
            )
        )
        end_time = time.perf_counter()

        if flights:
            with open(f"{crawler.AIRLINE.value}-{origin}-{destination}-{cabin_class.value}.json", "w") as f:
                json.dump([asdict(flight) for flight in flights], f, indent=2)
        else:
            print("No result")
        print(f"It took {end_time - start_time} seconds.")

    run("JFK", "LAX", CabinClass.Economy)
    # run("DFW", "JFK", CabinClass.Economy)
