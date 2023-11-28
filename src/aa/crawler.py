import datetime
from collections import namedtuple
from typing import Iterator, List

import requests

from src.aa.constants import BookingCode2AmericanCabinClass, CabinClass2BookingCode
from src.aa.headers import GET_FLIGHT_POINTS_HEADDER
from src.base import RequestsBasedAirlineCrawler
from src.constants import Airline, CabinClass
from src.exceptions import LiveCheckerException
from src.schema import CashFee, Flight, FlightSegment

FlightTime = namedtuple("FlightTime", ["date", "time", "timezone"])


def parse_datetime(time_format_string: str) -> FlightTime:
    parsed_datetime = datetime.datetime.strptime(time_format_string, "%Y-%m-%dT%H:%M:%S.%f%z")
    return FlightTime(
        date=parsed_datetime.date().isoformat(),
        time=parsed_datetime.time().strftime("%H:%M"),
        timezone=f"{parsed_datetime.tzinfo}",
    )


class AmericanAirlineCrawler(RequestsBasedAirlineCrawler):
    AIRLINE = Airline.AmericanAirline

    def _run(
        self,
        origin: str,
        destination: str,
        departure_date: datetime.date,
        cabin_class: CabinClass = CabinClass.Economy,
    ) -> Iterator[Flight]:
        json_data = {
            "metadata": {
                "selectedProducts": [],
                "tripType": "OneWay",
                "udo": {},
            },
            "passengers": [
                {
                    "type": "adult",
                    "count": 1,
                },
            ],
            "requestHeader": {
                "clientId": "AAcom",
            },
            "slices": [
                {
                    "allCarriers": True,
                    "cabin": "",
                    "departureDate": departure_date.isoformat(),
                    "destination": destination,
                    "destinationNearbyAirports": False,
                    "maxStops": None,
                    "origin": origin,
                    "originNearbyAirports": False,
                },
            ],
            "tripOptions": {
                "searchType": "Award",
                "corporateBooking": False,
                "locale": "en_US",
            },
            "loyaltyInfo": None,
            "queryParams": {
                "sliceIndex": 0,
                "sessionId": "",
                "solutionSet": "",
                "solutionId": "",
            },
        }

        try:
            response = requests.post(
                "https://www.aa.com/booking/api/search/itinerary",
                headers=GET_FLIGHT_POINTS_HEADDER,
                json=json_data,
            )
            if response.status_code != 200:
                raise LiveCheckerException(
                    airline=Airline.AmericanAirline,
                    origin=origin,
                    destination=destination,
                    date=departure_date.isoformat(),
                    data=response.text,
                )

            data = response.json()
            if data["error"]:
                raise LiveCheckerException(
                    airline=Airline.AmericanAirline,
                    origin=origin,
                    destination=destination,
                    date=departure_date.isoformat(),
                    data=response.text,
                )

            slices = data.get("slices", [])
            for slice in slices:
                segments: List[FlightSegment] = []
                for slice_segment in slice.get("segments", []):
                    departure_datetime = slice_segment.get("departureDateTime")
                    segment_departure_datetime = parse_datetime(departure_datetime) if departure_datetime else None

                    arrival_datetime = slice_segment.get("arrivalDateTime")
                    segment_arrival_datetime = parse_datetime(arrival_datetime) if arrival_datetime else None
                    segment_aircraft = None
                    segment_legs = slice_segment.get("legs", [])
                    if segment_legs:
                        segment_leg = segment_legs[0]
                        aircraft = [
                            segment_leg.get("aircraft", {}).get("code", ""),
                            segment_leg.get("aircraft", {}).get("shortName", ""),
                        ]
                        segment_aircraft = "-".join([_it.strip() for _it in aircraft if _it.strip()])

                    segments.append(
                        FlightSegment(
                            origin=slice_segment.get("origin", {}).get("code", ""),
                            destination=slice_segment.get("destination", {}).get("code", ""),
                            departure_date=segment_departure_datetime.date,
                            departure_time=segment_departure_datetime.time,
                            departure_timezone=segment_departure_datetime.timezone,
                            arrival_date=segment_arrival_datetime.date,
                            arrival_time=segment_arrival_datetime.time,
                            arrival_timezone=segment_arrival_datetime.timezone,
                            aircraft=segment_aircraft,
                            flight_number=slice_segment.get("flight", {}).get("flightNumber", ""),
                            carrier=slice_segment.get("flight", {}).get("carrierCode"),
                        )
                    )

                for cabin_price in slice.get("pricingDetail", []):
                    extended_fare_code = cabin_price.get("extendedFareCode")

                    if not extended_fare_code:
                        continue

                    fare_code = extended_fare_code[0]
                    if fare_code not in CabinClass2BookingCode[cabin_class]:
                        continue

                    yield Flight(
                        origin=slice.get("origin", {}).get("code", ""),
                        destination=slice.get("destination", {}).get("code", ""),
                        cabin_class=str(cabin_class.value),
                        airline_cabin_class=BookingCode2AmericanCabinClass[fare_code],
                        points=cabin_price.get("perPassengerAwardPoints", -1),
                        cash_fee=CashFee(
                            amount=cabin_price.get("perPassengerTaxesAndFees", {}).get("amount", 0),
                            currency=cabin_price.get("perPassengerTaxesAndFees", {}).get("currency"),
                        ),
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
        crawler = AmericanAirlineCrawler()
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
