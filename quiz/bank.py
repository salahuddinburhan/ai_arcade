"""Questions the practice question writer knows. The first option is always the right one;
code shuffles the options and keeps the key to itself."""

QUESTIONS = [
    ("science", "Which planet is known as the Red Planet?", ["Mars", "Venus", "Jupiter", "Mercury"]),
    ("science", "What gas do plants take in to make their food?", ["Carbon dioxide", "Oxygen", "Nitrogen", "Helium"]),
    ("science", "How many bones are in an adult human body?", ["206", "186", "226", "306"]),
    ("science", "What is the chemical symbol for gold?", ["Au", "Ag", "Gd", "Go"]),
    ("science", "At sea level, at what temperature does water boil in Celsius?", ["100", "90", "110", "120"]),
    ("geography", "What is the capital of Japan?", ["Tokyo", "Kyoto", "Osaka", "Seoul"]),
    ("geography", "Which is the longest river in Africa?", ["Nile", "Congo", "Niger", "Zambezi"]),
    ("geography", "Which ocean is the largest?", ["Pacific", "Atlantic", "Indian", "Arctic"]),
    ("geography", "Which country has the most people living in it?", ["India", "United States", "Brazil", "Russia"]),
    ("geography", "On which continent is the Sahara Desert?", ["Africa", "Asia", "Australia", "South America"]),
    ("history", "Who was the first person to walk on the Moon?", ["Neil Armstrong", "Buzz Aldrin", "Yuri Gagarin", "John Glenn"]),
    ("history", "In which year did the Second World War end?", ["1945", "1939", "1918", "1950"]),
    ("history", "Which ancient people built Machu Picchu?", ["The Inca", "The Maya", "The Aztecs", "The Romans"]),
    ("history", "Who painted the Mona Lisa?", ["Leonardo da Vinci", "Michelangelo", "Raphael", "Rembrandt"]),
    ("history", "Which wall fell in 1989?", ["The Berlin Wall", "Hadrian's Wall", "The Great Wall", "The Western Wall"]),
    ("food", "Which country is the home of sushi?", ["Japan", "China", "Thailand", "Korea"]),
    ("food", "What is the main ingredient of guacamole?", ["Avocado", "Tomato", "Lime", "Pepper"]),
    ("food", "Which nut is used to make marzipan?", ["Almond", "Walnut", "Cashew", "Hazelnut"]),
    ("food", "What kind of food is a shiitake?", ["Mushroom", "Seaweed", "Noodle", "Fish"]),
    ("food", "Which spice gives paella its yellow colour?", ["Saffron", "Turmeric", "Paprika", "Cumin"]),
]

ANSWERS = {question: options[0] for _, question, options in QUESTIONS}
