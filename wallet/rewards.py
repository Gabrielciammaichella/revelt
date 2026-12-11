"""Reward catalog for the RVPOINTS redemption page."""


REWARDS = [
    {"code": "netflix-year", "name": "Netflix · 1 año de suscripción", "points": 70000, "image": "netflix.png", "kind": "digital", "description": "Suscripción por 12 meses."},
    {"code": "spotify-year", "name": "Spotify · 1 año de suscripción", "points": 70000, "image": "spotify.png", "kind": "digital", "description": "Suscripción por 12 meses."},
    {"code": "crunchyroll-year", "name": "Crunchyroll · 1 año de suscripción", "points": 70000, "image": "crunchyroll.png", "kind": "digital", "description": "Suscripción por 12 meses."},
    {"code": "hbo-max-year", "name": "HBO Max · 1 año de suscripción", "points": 70000, "image": "hbomax.webp", "kind": "digital", "description": "Suscripción por 12 meses."},
    {"code": "paramount-year", "name": "Paramount+ · 1 año de suscripción", "points": 70000, "image": "paramount.webp", "kind": "digital", "description": "Suscripción por 12 meses."},
    {"code": "prime-video-year", "name": "Prime Video · 1 año de suscripción", "points": 70000, "image": "prime-video.png", "kind": "digital", "description": "Suscripción por 12 meses."},
    {"code": "disney-plus-year", "name": "Disney+ · 1 año de suscripción", "points": 70000, "image": "disney-plus.jpg", "kind": "digital", "description": "Suscripción por 12 meses."},
    {"code": "ezviz-camera", "name": "EZVIZ cámara exterior 4G WiFi con panel solar", "points": 75000, "image": "ezviz-camera.jpg", "kind": "physical"},
    {"code": "powerbank-nobis", "name": "NOBIS batería externa 20.000 mAh 65 W", "points": 90000, "image": "powerbank.jpg", "kind": "physical"},
    {"code": "sony-wh-ch520", "name": "Sony WH-CH520 Bluetooth · Beige", "points": 100000, "image": "headphones.jpg", "kind": "physical"},
    {"code": "xbox-gift-100", "name": "Tarjeta regalo Xbox Global · USD 100", "points": 130000, "image": "xbox-gift.jpg", "kind": "digital", "description": "Código enviado por correo electrónico."},
    {"code": "playstation-gift-100", "name": "PlayStation Store · 100 € · cuenta española", "points": 130000, "image": "playstation-gift.jpg", "kind": "digital", "description": "Código enviado por correo electrónico. Cuenta española."},
    {"code": "amazon-gift-100", "name": "Tarjeta regalo digital Amazon · USD 100", "points": 135000, "image": "amazon-gift.jpg", "kind": "digital", "description": "Código digital."},
    {"code": "puma-anzarun-black", "name": "PUMA Anzarun Lite · Negro · Unisex", "points": 160000, "image": "puma-black.jpg", "kind": "physical", "description": "Talles disponibles: 37 al 43."},
    {"code": "puma-anzarun-white", "name": "PUMA Anzarun Lite · Blanco · Unisex", "points": 160000, "image": "puma-white.jpg", "kind": "physical", "description": "Talles disponibles: 37 al 43."},
    {"code": "keyboard-mouse", "name": "Combo teclado y ratón inalámbrico TopMate", "points": 170000, "image": "keyboard-mouse.jpg", "kind": "physical"},
    {"code": "tristar-coffee-maker", "name": "Cafetera de goteo Tristar · 6 tazas", "points": 180000, "image": "coffee-maker.jpg", "kind": "physical"},
    {"code": "songmics-gaming-chair", "name": "Silla gaming SONGMICS con reposapiés", "points": 250000, "image": "gaming-chair.jpg", "kind": "physical"},
    {"code": "homcom-dining-set", "name": "HOMCOM mesa y sillas · 5 piezas", "points": 340000, "image": "dining-table.jpg", "kind": "physical"},
    {"code": "balay-washer", "name": "Lavadora Balay · 8 kg · Clase A", "points": 450000, "image": "appliance-placeholder.svg", "kind": "physical", "description": "Tapa desmontable · acero antihuellas."},
    {"code": "poco-x8-pro", "name": "Xiaomi POCO X8 Pro · 8/256 GB · Blanco", "points": 450000, "image": "poco-x8.jpg", "kind": "physical"},
    {"code": "iphone-16-pro-titanio", "name": "iPhone 16 Pro (256 GB) - Titanio", "points": 500000, "image": "iphone-16-pro-titanium.jpg", "kind": "physical"},
    {"code": "realme-c71", "name": "realme C71 · 12/256 GB · Verde", "points": 550000, "image": "realme-c71.jpg", "kind": "physical"},
    {"code": "xiaomi-tv-32", "name": "Xiaomi TV 32 pulgadas · HD · 2026", "points": 570000, "image": "xiaomi-tv-32.jpg", "kind": "physical"},
    {"code": "iphone-14-refurbished", "name": "Apple iPhone 14 · 128 GB · Azul reacondicionado", "points": 600000, "image": "iphone-14.jpg", "kind": "physical"},
    {"code": "xiaomi-tv-55", "name": "Xiaomi TV Pro 55 pulgadas · 4K QLED · 2026", "points": 600000, "image": "xiaomi-tv-55.jpg", "kind": "physical"},
    {"code": "iphone-16-white", "name": "Apple iPhone 16 · 128 GB · Blanco + funda MagSafe", "points": 700000, "image": "iphone-16-white.jpg", "kind": "physical"},
    {"code": "lenovo-chromebook-duet", "name": "Lenovo Chromebook Duet Gen 9 · 11 pulgadas", "points": 750000, "image": "chromebook-duet.jpg", "kind": "physical", "description": "8 GB RAM · 128 GB eMMC · incluye lápiz."},
    {"code": "iphone-18-pro-black", "name": "Apple iPhone 18 Pro · 256 GB · Negro", "points": 800000, "image": "iphone-18-pro.jpg", "kind": "physical"},
    {"code": "iphone-17-pro-max-silver", "name": "Apple iPhone 17 Pro Max · 256 GB · Plata", "points": 950000, "image": "iphone-17-pro-max.webp", "kind": "physical", "featured": True},
]

REWARDS_BY_CODE = {reward["code"]: reward for reward in REWARDS}
