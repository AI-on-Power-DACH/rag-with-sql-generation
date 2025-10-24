import random

from sqlalchemy import Engine
from sqlmodel import Session

from models import Customer
from models import Orders
from models import Product


def get_sample_customers() -> list[Customer]:
    return [
        Customer(name="Alpenglück Biotechnologie GmbH", address="Schneebergweg 23, 87645 Wintersport City, Germany"),
        Customer(name="Wunderwerkstatt Ingenieursbüro", address="Zauberergasse 99, 66666 Hexenland, Germany"),
        Customer(name="Guten Tag Gaststätten GmbH & Co. KG", address="Edelstoffstrasse 1, 22222 Bierland, Germany"),
        Customer(name="Federkiel & Schnecke Maschinenbau KG", address="Nadelstrasse 45, 40400 Maschinenstadt, Germany"),
        Customer(name="BrauHaus Franken GmbH", address="Bierkrugweg 7, 99999 Oktoberfest, Germany"),
    ]


def get_sample_products() -> list[Product]:
    return [
        Product(name="Wood", price=19.95),
        Product(name="Iron", price=129.99),
        Product(name="Glas", price=52.90),
    ]


def get_sample_orders(customers: list[Customer], products: list[Product], sample_size) -> list[Orders]:
    random_customer_sequence = random.choices(customers, k=sample_size)
    orders = []

    for customer in random_customer_sequence:
        n_products = random.choice(range(1, len(products) + 1))
        random_product_sequence = random.sample(products, n_products)
        orders.append(Orders(customer_id=customer.id, products=random_product_sequence))

    return orders



def create_sample_data(engine: Engine, sample_size: int = 20):
    sample_customers = get_sample_customers()
    sample_products = get_sample_products()
    sample_orders = get_sample_orders(sample_customers, sample_products, sample_size)

    with Session(engine) as session:
        for sample_customer in sample_customers:
            session.add(sample_customer)
        for sample_product in sample_products:
            session.add(sample_product)
        for sample_order in sample_orders:
            session.add(sample_order)

        session.commit()
