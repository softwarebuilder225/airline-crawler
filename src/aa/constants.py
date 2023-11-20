from crawlers.constants import CabinClass

CabinClass2BookingCode = {
    CabinClass.Economy: ["B", "G", "H", "K", "L", "M", "N", "O", "Q", "V", "S", "Y"],
    CabinClass.PremiumEconomy: ["P", "W"],
    CabinClass.Business: ["C", "D", "I", "J", "R"],
    CabinClass.First: ["A", "F"],
}

BookingCode2AmericanCabinClass = {
    "Y": "Main Cabin",
    "J": "Business",
    "F": "First",
}
