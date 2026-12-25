"""Fictional businesses served only through the test HTTP transport."""

import httpx

from tests.test_crawl import U
from . import more

MARKETS = {
    **more.MARKETS,
    "transport": (
        "Request a quote",
        [
            (
                "/",
                "Synthetic freight dispatch",
                "Choose a pickup window and tell dispatch where the load needs to go. Include access restrictions and a consignee phone number.",
            ),
            (
                "/areas/north",
                "Synthetic northern service area",
                "Northern routes serve rural farms and hillside depots. Check bridge clearances before reserving a tall vehicle for mountain roads.",
            ),
            (
                "/areas/port",
                "Synthetic port service area",
                "Harbour deliveries require customs documents and container release codes. Drivers collect gate passes at the terminal office near the docks.",
            ),
            (
                "/fleet",
                "Synthetic fleet capacity",
                "Compare enclosed vans for delicate parcels with flatbed trailers for bulky machinery. Forklift access depends on pallet height and weight.",
            ),
            (
                "/quote",
                "Synthetic freight quotation",
                "Rates depend on distance, fuel and handling. Specify whether the shipment needs refrigeration or insurance and request a written estimate.",
            ),
        ],
        """Before booking freight, measure the length, width and height of each packed item. Mark fragile goods clearly and keep the packing list with the load. Our dispatch team will review your route and select a suitable truck. Let us know if the pickup point has no loading bay or if a driver will need help unloading. Arrange for someone to sign on arrival and keep a copy of the delivery receipt. If plans change, contact dispatch with your reference number so we can update the schedule before the vehicle leaves the depot.""",
    ),
    "commerce": (
        "Add to cart",
        [
            (
                "/",
                "Synthetic paper studio",
                "Explore handmade notebooks and cards designed for thoughtful gifts. Pick a cover colour and preview the artwork before adding a message.",
            ),
            (
                "/collections",
                "Synthetic journal collections",
                "Browse pocket diaries for daily travel or large sketchbooks for the desk. Filter by binding style and compare ruled versus plain pages.",
            ),
            (
                "/products/linen",
                "Synthetic linen journal",
                "This cloth bound edition opens flat for writing in ink. A ribbon bookmark and elastic closure protect your notes inside a bag.",
            ),
            (
                "/personalize",
                "Synthetic personalization options",
                "Choose foil lettering or blind embossing. Type initials exactly as they should appear and approve the proof carefully before printing begins.",
            ),
            (
                "/products/shipping-returns",
                "Synthetic shipping and returns policy",
                "Track parcels through the carrier portal. Return unused stock in original packaging with proof of purchase. Custom orders qualify only for damage.",
            ),
        ],
        """Our studio makes stationery in small batches. The paper may vary slightly in shade from one batch to the next. To arrange a gift, select the wrapping option at checkout and enter the recipient address separately from your billing details. We send a confirmation by email once your order is placed. Please check the details and let us know about any mistakes before we start work. For help choosing a format, ask the team for a sample sheet or a photograph taken in natural light so you can compare finishes.""",
    ),
    "local": (
        "Book a lesson",
        [
            (
                "/",
                "Synthetic tutoring centre",
                "Meet a tutor to discuss learning goals and subject choices. Bring recent schoolwork to help us plan an introductory lesson together.",
            ),
            (
                "/locations/east",
                "Synthetic east campus",
                "The east classroom sits beside the library near the bus stop. Follow the garden path to reception for accessible ground floor seating.",
            ),
            (
                "/locations/west",
                "Synthetic west campus",
                "West branch visitors can park behind the theatre. Take the lift upstairs and wait in the family lounge opposite the science lab.",
            ),
            (
                "/reviews",
                "Synthetic family reviews",
                "Sample parent review for this fictional centre: The reading exercises helped us practise at home and our child enjoyed the group discussion.",
            ),
            (
                "/booking",
                "Synthetic lesson booking",
                "Reserve an evening appointment through WhatsApp. Share your preferred location and availability with the coordinator and confirm the date by message.",
            ),
        ],
        """Each session begins with a short conversation about what the student found difficult during the week. We work through an example together before moving on to independent practice. Students can ask questions at any point and take a break between activities. At the end of class the tutor writes down a suggestion for further study and explains how parents can support the work at home. Please tell us in advance about any materials or equipment your child needs so we can prepare a suitable space before you arrive.""",
    ),
}


def resources(orphan=""):
    loc = f"<url><loc>{U}{orphan.lstrip('/')}</loc></url>" if orphan else ""
    return {
        "/robots.txt": (200, "User-agent: *\nAllow: /"),
        "/llms.txt": (200, "# Synthetic site"),
        "/sitemap.xml": (200, f"<urlset>{loc}</urlset>"),
    }


def page(
    path,
    title,
    body,
    links,
    *,
    lang="en",
    extra="",
    missing=False,
    thin=False,
    duplicate=None,
    canonical_path=None,
    schema="WebPage",
    image="/sample.png",
    alt="Sample illustration",
):
    label = duplicate or title
    metadata = (
        ""
        if missing
        else f'<title>{label}</title><meta name="description" content="{label} — {body[:80] if not duplicate else duplicate}">'
    )
    canonical = (
        "" if thin else f'<link rel="canonical" href="{canonical_path or path}">'
    )
    heading = "" if missing else f"<h1>{title}</h1>"
    alt_attr = "" if missing or alt is None else f'alt="{alt}"'
    markup = f' itemscope itemtype="https://schema.org/{schema}"' if schema else ""
    return (
        200,
        f"""<html lang="{lang}"><head>{metadata}{canonical}{extra}
    <meta name="viewport" content="width=device-width"></head>
    <body{markup}><main>{heading}
    <h2>{title} details</h2><p>{body}</p><img src="{image}" {alt_attr}></main>
    <footer>{links}</footer></body></html>""",
    )


def slow_response(request, clock):
    clock.sleep(3)
    return httpx.Response(
        200, text="Synthetic hours", headers={"content-type": "text/plain"}
    )


def market(name: str, broken: bool) -> dict:
    """Link all pages from home or chain them to reach a core page at depth four."""
    if name in more.MARKETS:
        return market_routes(name, broken)
    cta, pages, guide = MARKETS[name]
    routes = resources("/archive" if broken else "")
    contact = "https://wa.me/10000000000" if name == "local" else "tel:123"
    for i, (path, title, intro) in enumerate(pages):
        links = f'<a href="{contact}">{"WhatsApp" if name == "local" and not broken else "Help desk"}</a><a href="#about">About</a>'
        links += f"<button>{'Click here' if broken and not i else cta}</button>"
        targets = pages[i + 1 : i + 2] if broken else ([] if i else pages[1:])
        links += "".join(f'<a href="{url}">{text}</a>' for url, text, _ in targets)
        if broken and not i:
            links += '<a href="/gone">Map</a><a href="/old">History</a><a href="/slow">Hours</a><a href="/hang">Availability</a>'
        thin = broken and i == 3
        routes[path] = page(
            path,
            title,
            intro if thin else intro + " " + guide,
            links,
            missing=broken and i == 1,
            thin=thin,
            canonical_path="/" if broken and i == 2 else None,
            duplicate="Synthetic shared listing" if broken and i in (0, 2) else None,
        )
    if broken:
        routes.update(
            {
                "/gone": (404, ""),
                "/slow": slow_response,
                "/hang": httpx.ReadTimeout("synthetic stall"),
                "/old": (301, "", {"location": "/older"}),
                "/older": (302, "", {"location": "/legacy"}),
                "/legacy": (301, "", {"location": "/history"}),
                "/history": (200, "Synthetic history", {"content-type": "text/plain"}),
                "/archive": page(
                    "/archive",
                    "Synthetic archive records",
                    "Archived documents describe previous seasons, retired plans, obsolete schedules and historical terms kept for reference by returning customers. "
                    + guide,
                    "",
                ),
            }
        )
    return routes


def market_routes(name: str, broken: bool) -> dict:
    cta, pages, guide = MARKETS[name]
    intros = {url: intro for url, _, intro in pages}
    orphan = "/blog/reviews" if broken and name == "saas" else ""
    routes = resources(orphan)
    for path, title, intro in pages:
        links = '<a href="tel:123">Help desk</a><a href="#about">About</a>'
        if path == "/":
            links += "".join(
                f'<a href="{url}">{label}</a>'
                for url, label, _ in pages[1:]
                if url != orphan
            )
        if name == "restaurant":
            links += '<a href="/delivery">Delivery</a>'
            if path == "/":
                links += f'<a href="{"/booking" if broken else "/visit"}">{cta}</a>'
                if broken:
                    routes["/booking"] = (404, "")
        elif broken and path == "/courses/glaze":
            links += '<a href="/enrol">Enrol now</a>'
            routes["/enrol"] = (404, "")
        elif not (broken and path == "/pricing"):
            links += (
                f"<button>{'Request a demo' if path == '/pricing' else cta}</button>"
            )

        body = intro + " " + guide
        if broken and path == "/areas/west":
            body = intros["/areas/east"] + " " + guide
        if broken and path == "/listings/loft":
            body = intro
        if path == "/courses/wheel":
            body = intro if broken else body + " Classes begin on 12 May 2027."
        photos = {"/menu/lunch": "Squash soup", "/listings/loft": "Loft kitchen"}
        schema = "Menu" if path.startswith("/menu/") else "WebPage"
        routes[path] = page(
            path,
            title,
            body,
            links,
            image=f"{path}.jpg" if path in photos else "/sample.png",
            alt=None
            if broken and path in photos
            else photos.get(path, "Sample illustration"),
            schema=None if broken and path == "/menu/lunch" else schema,
        )
    return routes
