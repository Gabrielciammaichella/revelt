from decimal import Decimal


OFFERS = (
    {"code": "proyecto-01", "category": "proyecto", "name": "Proyecto aeronáutico 1", "image": "comercio-proyecto-diario-preview.jpg", "investment": Decimal("20000.00"), "gain": Decimal("360000.00"), "cycle_days": 180, "daily_gain": Decimal("2000.00")},
    {"code": "proyecto-02", "category": "proyecto", "name": "Proyecto aeronáutico 2", "image": "proyecto-aeronautico-02.jpg", "investment": Decimal("50000.00"), "gain": Decimal("900000.00"), "cycle_days": 180, "daily_gain": Decimal("5000.00")},
    {"code": "proyecto-03", "category": "proyecto", "name": "Proyecto aeronáutico 3", "image": "proyecto-aeronautico-03.jpg", "investment": Decimal("130000.00"), "gain": Decimal("2520000.00"), "cycle_days": 180, "daily_gain": Decimal("14000.00")},
    {"code": "basico-diario-01", "category": "basic", "name": "Ganancia diaria con pago diario", "image": "comercio-inicial-ciclo-diario.jpg", "investment": Decimal("20000.00"), "gain": Decimal("144000.00"), "cycle_days": 80, "daily_gain": Decimal("1800.00")},
    {"code": "comercio-01", "category": "basic", "name": "Comercio inicial", "image": "comercio-01.jpg", "investment": Decimal("14899.00"), "gain": Decimal("22700.00"), "cycle_days": 10, "daily_gain": None},
    {"code": "comercio-02", "category": "basic", "name": "Comercio secundario", "image": "comercio-02.jpg", "investment": Decimal("25000.00"), "gain": Decimal("40900.00"), "cycle_days": 8, "daily_gain": None},
    {"code": "comercio-03", "category": "basic", "name": "Comercio terciario", "image": "comercio-03.jpg", "investment": Decimal("42500.00"), "gain": Decimal("70700.00"), "cycle_days": 6, "daily_gain": None},
    {"code": "comercio-04", "category": "basic", "name": "Comercio cuaternario", "image": "comercio-04.jpg", "investment": Decimal("82000.00"), "gain": Decimal("130000.00"), "cycle_days": 5, "daily_gain": None},
    {"code": "comercio-05", "category": "basic", "name": "Comercio quinario", "image": "comercio-05.jpg", "investment": Decimal("100000.00"), "gain": Decimal("170000.00"), "cycle_days": 4, "daily_gain": None},
    {"code": "comercio-06", "category": "basic", "name": "Comercio senario", "image": "comercio-06.jpg", "investment": Decimal("142800.00"), "gain": Decimal("250000.00"), "cycle_days": 3, "daily_gain": None},
    {"code": "comercio-07", "category": "basic", "name": "Comercio septenario", "image": "comercio-07.jpg", "investment": Decimal("200000.00"), "gain": Decimal("430000.00"), "cycle_days": 3, "daily_gain": None},
    {"code": "comercio-08", "category": "basic", "name": "Comercio octonario", "image": "comercio-08.jpg", "investment": Decimal("350000.00"), "gain": Decimal("600000.00"), "cycle_days": 3, "daily_gain": None},
    {"code": "paquete-diario-01", "category": "packages", "name": "Paquete ciclo diario 1", "image": "paquete-ciclo-diario-01.jpg", "investment": Decimal("50000.00"), "gain": Decimal("750000.00"), "cycle_days": 30, "daily_gain": Decimal("25000.00")},
    {"code": "paquete-diario-02", "category": "packages", "name": "Paquete ciclo diario 2", "image": "paquete-ciclo-diario-02.jpg", "investment": Decimal("100000.00"), "gain": Decimal("1500000.00"), "cycle_days": 30, "daily_gain": Decimal("50000.00")},
    {"code": "paquete-diario-03", "category": "packages", "name": "Paquete ciclo diario 3", "image": "paquete-ciclo-diario-03.jpg", "investment": Decimal("150000.00"), "gain": Decimal("2250000.00"), "cycle_days": 30, "daily_gain": Decimal("75000.00")},
    {"code": "paquete-diario-04", "category": "packages", "name": "Paquete ciclo diario 4", "image": "paquete-ciclo-diario-04.jpg", "investment": Decimal("225000.00"), "gain": Decimal("3750000.00"), "cycle_days": 30, "daily_gain": Decimal("125000.00")},
    {"code": "diario-01", "category": "daily", "name": "Comercio diario 1", "image": "comercio-diario-01.jpg", "investment": Decimal("30000.00"), "gain": Decimal("125000.00"), "cycle_days": 50, "daily_gain": Decimal("2500.00")},
    {"code": "diario-02", "category": "daily", "name": "Comercio diario 2", "image": "comercio-diario-02.jpg", "investment": Decimal("120000.00"), "gain": Decimal("315000.00"), "cycle_days": 70, "daily_gain": Decimal("4500.00")},
    {"code": "diario-03", "category": "daily", "name": "Comercio diario 3", "image": "comercio-diario-03.jpg", "investment": Decimal("500000.00"), "gain": Decimal("920000.00"), "cycle_days": 80, "daily_gain": Decimal("11500.00")},
    {"code": "diario-04", "category": "daily", "name": "Comercio diario 4", "image": "comercio-diario-04.jpg", "investment": Decimal("70000.00"), "gain": Decimal("1050000.00"), "cycle_days": 70, "daily_gain": Decimal("15000.00")},
    {"code": "diario-05", "category": "daily", "name": "Comercio diario 5", "image": "comercio-diario-05.jpg", "investment": Decimal("150000.00"), "gain": Decimal("3000000.00"), "cycle_days": 150, "daily_gain": Decimal("20000.00")},
    {"code": "diario-06", "category": "daily", "name": "Comercio diario 6", "image": "comercio-diario-06.jpg", "investment": Decimal("200000.00"), "gain": Decimal("6282000.00"), "cycle_days": 180, "daily_gain": Decimal("34900.00")},
    {"code": "diario-07", "category": "daily", "name": "Comercio diario 7", "image": "comercio-diario-07.jpg", "investment": Decimal("350000.00"), "gain": Decimal("5000000.00"), "cycle_days": 100, "daily_gain": Decimal("50000.00")},
    {"code": "diario-08", "category": "daily", "name": "Comercio diario 8", "image": "comercio-diario-08.jpg", "investment": Decimal("500000.00"), "gain": Decimal("11700000.00"), "cycle_days": 130, "daily_gain": Decimal("90000.00")},
    {"code": "diario-09", "category": "daily", "name": "Comercio diario 9", "image": "comercio-diario-09.jpg", "investment": Decimal("750000.00"), "gain": Decimal("21750000.00"), "cycle_days": 150, "daily_gain": Decimal("145000.00")},
    {"code": "diario-10", "category": "daily", "name": "Comercio diario 10", "image": "comercio-diario-10.jpg", "investment": Decimal("1500000.00"), "gain": Decimal("63000000.00"), "cycle_days": 210, "daily_gain": Decimal("300000.00")},
    {"code": "hot-01", "category": "hot", "name": "Comercio Hot 1", "image": "comercio-hot-01.jpg", "investment": Decimal("1000000.00"), "gain": Decimal("7500000.00"), "cycle_days": 15, "daily_gain": Decimal("500000.00")},
    {"code": "hot-02", "category": "hot", "name": "Comercio Hot 2", "image": "comercio-hot-02.jpg", "investment": Decimal("1850000.00"), "gain": Decimal("12000000.00"), "cycle_days": 15, "daily_gain": Decimal("800000.00")},
    {"code": "hot-03", "category": "hot", "name": "Comercio Hot 3", "image": "comercio-hot-03.jpg", "investment": Decimal("2500000.00"), "gain": Decimal("32500000.00"), "cycle_days": 25, "daily_gain": Decimal("1300000.00")},
    {"code": "superhot-01", "category": "superhot", "name": "Comercio Super Hot 1", "image": "comercio-superhot-01.jpg", "investment": Decimal("500000.00"), "gain": Decimal("2400000.00"), "cycle_days": 2, "daily_gain": Decimal("1200000.00")},
    {"code": "superhot-02", "category": "superhot", "name": "Comercio Super Hot 2", "image": "comercio-superhot-02.jpg", "investment": Decimal("1700000.00"), "gain": Decimal("7200000.00"), "cycle_days": 2, "daily_gain": Decimal("3600000.00")},
    {"code": "superhot-03", "category": "superhot", "name": "Comercio Super Hot 3", "image": "comercio-superhot-03.jpg", "investment": Decimal("4000000.00"), "gain": Decimal("8900000.00"), "cycle_days": 1, "daily_gain": Decimal("8900000.00")},
)

OFFERS_BY_CODE = {offer["code"]: offer for offer in OFFERS}
