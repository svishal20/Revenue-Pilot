"""
Static reference data used by the seed script. Kept separate from the
seeding logic so the "what realistic data looks like" concerns are easy
to scan and tune independently of the insertion/orchestration code.
"""

# category -> (min_price, max_price) in INR — calibrated for a small/
# medium D2C lifestyle merchant so aggregate revenue/LTV figures stay
# demo-plausible (hundreds to low thousands per order, not enterprise
# electronics pricing).
CATEGORY_PRICE_RANGES: dict[str, tuple[int, int]] = {
    "Electronics": (399, 4999),
    "Apparel": (349, 2999),
    "Home & Kitchen": (249, 4999),
    "Beauty": (149, 1999),
    "Sports": (349, 3999),
    "Books": (149, 999),
    "Grocery": (49, 799),
    "Toys": (199, 1999),
}

CATEGORY_PRODUCT_NOUNS: dict[str, list[str]] = {
    "Electronics": [
        "Wireless Earbuds", "Bluetooth Speaker", "Smartwatch", "Laptop Stand",
        "Power Bank 10000mAh", "Noise Cancelling Headphones", "USB-C Hub",
        "Mechanical Keyboard", "Wireless Mouse", "Portable SSD 500GB",
        "Action Camera", "Smart Plug", "LED Desk Lamp", "Webcam 1080p",
        "Gaming Controller",
    ],
    "Apparel": [
        "Cotton T-Shirt", "Denim Jacket", "Running Shoes", "Formal Shirt",
        "Yoga Pants", "Wool Sweater", "Rain Jacket", "Chino Trousers",
        "Graphic Hoodie", "Linen Kurta", "Sports Cap", "Leather Belt",
        "Ankle Socks (Pack of 3)", "Summer Dress", "Track Pants",
    ],
    "Home & Kitchen": [
        "Non-Stick Frying Pan", "Electric Kettle", "Air Fryer",
        "Cotton Bedsheet Set", "Ceramic Dinner Set", "Vacuum Flask",
        "Study Table Lamp", "Wall Clock", "Storage Organizer Box",
        "Blender 500W", "Cushion Covers (Set of 5)", "Curtain Set",
        "Induction Cooktop", "Knife Set", "Door Mat",
    ],
    "Beauty": [
        "Face Wash 100ml", "Moisturizer Cream", "Sunscreen SPF50",
        "Matte Lipstick", "Shampoo 340ml", "Hair Serum", "Beard Oil",
        "Body Lotion", "Nail Polish Set", "Kajal Pencil", "Face Mask Pack",
        "Perfume 50ml", "Hair Dryer", "Makeup Brush Set", "Body Wash",
    ],
    "Sports": [
        "Yoga Mat", "Dumbbell Set 10kg", "Cricket Bat", "Football Size 5",
        "Resistance Bands Set", "Skipping Rope", "Badminton Racket",
        "Cycling Helmet", "Gym Gloves", "Water Bottle 1L",
        "Fitness Tracker Band", "Table Tennis Paddle", "Camping Tent 2-Person",
        "Hiking Backpack", "Protein Shaker",
    ],
    "Books": [
        "Self-Help Bestseller", "Fiction Novel", "Cookbook",
        "Children's Picture Book", "Business Strategy Guide",
        "Poetry Collection", "Mystery Thriller", "Biography",
        "History of India", "Personal Finance Guide", "Fantasy Novel",
        "Science for Beginners", "Travel Guide", "Productivity Journal",
        "Comic Book Bundle",
    ],
    "Grocery": [
        "Basmati Rice 5kg", "Cold-Pressed Coconut Oil 1L",
        "Whole Wheat Atta 5kg", "Green Tea Bags (25pk)",
        "Roasted Almonds 250g", "Organic Honey 500g", "Masala Chai Powder",
        "Dark Chocolate Bar", "Instant Noodles (Pack of 6)",
        "Peanut Butter 350g", "Mixed Dry Fruits 500g",
        "Filter Coffee Powder", "Cornflakes 500g", "Ghee 1L",
        "Herbal Tea Sampler",
    ],
    "Toys": [
        "Building Blocks Set", "Remote Control Car", "Puzzle 500 Pieces",
        "Plush Teddy Bear", "Board Game Family Pack", "Art & Craft Kit",
        "Action Figure", "Educational Flash Cards", "Toy Kitchen Set",
        "Kids Bicycle", "Musical Toy Piano", "Water Gun", "Kite Set",
        "Slime Kit", "Story Cube Game",
    ],
}

PRODUCT_NAME_SUFFIXES = ["", " Pro", " Max", " Lite", " V2", " Classic", " Plus"]

# Roughly how many products to generate per category (>= 500 total).
PRODUCTS_PER_CATEGORY = 65
