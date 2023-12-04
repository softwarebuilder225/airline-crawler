from src.constants import CabinClass

CabinClassCodeMapping = {
    CabinClass.Economy: "MIN-ECONOMY-SURP-OR-DISP",
    CabinClass.PremiumEconomy: "ECO-PREMIUM-DISP",
    CabinClass.Business: "MIN-BUSINESS-SURP",
    CabinClass.First: "MIN-BUSINESS-DISP",
}

# Mapping for Zenrows
CabinClassZenrowsCodeMapping = {
    CabinClass.Economy: "Economy",
    CabinClass.PremiumEconomy: "Premium Economy",
    CabinClass.Business: "Business",
    CabinClass.First: "First",
}
