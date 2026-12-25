"""Fictional market copy and route-specific mutations for Task 013."""

MARKETS = {
    "restaurant": (
        "Reserve a table",
        [
            (
                "/",
                "Synthetic Orchard Kitchen",
                "Join us for a seasonal meal beside the market garden. Choose between the shaded courtyard and a quiet table inside the old mill.",
            ),
            (
                "/menu/lunch",
                "Synthetic lunch menu",
                "Roast squash soup comes with toasted pumpkin seeds and sourdough bread. For a lighter lunch try the pear salad with mustard dressing.",
            ),
            (
                "/menu/dinner",
                "Synthetic evening menu",
                "Charred river trout is served with new potatoes and lemon butter. Our vegan main pairs grilled mushrooms with lentils and fresh herbs.",
            ),
            (
                "/visit",
                "Synthetic location and hours",
                "Find us at 8 Mill Lane opposite the fountain. We open Tuesday through Sunday from noon until nine and close every Monday.",
            ),
            (
                "/delivery",
                "Synthetic delivery options",
                "Choose a doorstep drop or meet the courier outside your building. Send directions for the entrance and include a working doorbell number.",
            ),
        ],
        """Our kitchen buys fresh produce from nearby farms each morning. Dishes change with the harvest and a few items may sell out before the end of service. Please tell your server about allergies when you arrive so the chef can check every ingredient. We use shared pans and cannot guarantee that traces of nuts are absent. For a large party please send us your preferred time and the number of children in your group. We can set aside high chairs and make room for a wheelchair near the entrance.""",
    ),
    "saas": (
        "Sign up",
        [
            (
                "/",
                "Synthetic Beacon workspace",
                "Organise incident reviews in a shared workspace. Invite the response team to annotate events and assign owners for follow up tasks.",
            ),
            (
                "/pricing",
                "Synthetic workspace pricing",
                "The starter plan costs five dollars per seat each month. The team plan adds private projects and longer retention for twice that price.",
            ),
            (
                "/features/alerts",
                "Synthetic alert routing",
                "Route urgent messages to the engineer on duty using a weekly rotation. Silence routine warnings during planned maintenance and record exceptions.",
            ),
            (
                "/features/export",
                "Synthetic timeline export",
                "Download selected events as a spreadsheet for further analysis. Choose columns and remove personal details before sharing a file with external partners.",
            ),
            (
                "/docs",
                "Synthetic setup documentation",
                "Create a project and select a local time zone. Open settings to configure access groups and send a test notification to yourself.",
            ),
            (
                "/blog/reviews",
                "Synthetic incident review blog",
                "A useful review begins with a timeline of observations. Ask participants what information they had available before discussing possible changes to procedure.",
            ),
        ],
        """Start with a sample project to explore the tools without importing company data. A workspace administrator can change permissions for each member and remove guest access at any time. When you are ready to move your work into a permanent project, check the storage policy with your team first. Keep a separate copy of important records and agree on a schedule for deleting old files. Our support desk can help you choose a configuration and explain how to transfer ownership if someone leaves the organisation.""",
    ),
    "real_estate": (
        "Enquire about a viewing",
        [
            (
                "/",
                "Synthetic Harbour Homes",
                "Explore homes along the coast and compare nearby schools and transport. Tell our team which streets you prefer and when you can move.",
            ),
            (
                "/listings/loft",
                "Synthetic warehouse loft",
                "Tall windows light the open kitchen in this converted warehouse. A private lift serves the upstairs bedrooms and a shared rooftop terrace.",
            ),
            (
                "/listings/cottage",
                "Synthetic garden cottage",
                "A brick path winds past mature apple trees to a detached cottage. The ground floor study overlooks a fenced garden with a shed.",
            ),
            (
                "/agents/lee",
                "Synthetic agent Lee",
                "Lee handles waterfront rentals and can arrange evening tours for commuters. Send questions about lease terms or pet restrictions ahead of time.",
            ),
            (
                "/agents/sam",
                "Synthetic agent Sam",
                "Sam specialises in older buildings and helps buyers locate renovation records. Bring a list of repairs to discuss during the inspection.",
            ),
            (
                "/areas/east",
                "Synthetic east area guide",
                "The eastern district has a busy ferry terminal and a covered fish market. Cyclists can follow a waterfront trail to the university.",
            ),
            (
                "/areas/west",
                "Synthetic west area guide",
                "Western suburbs surround a wooded park with playgrounds and picnic shelters. Local buses run from the village square to the railway station.",
            ),
        ],
        """Before arranging a visit, decide how much space you need and which features are essential. Ask the agent for a floor plan and check whether the measurements include outdoor areas. Photographs show the property at the time of inspection and furniture may have changed since then. Confirm any parking arrangements and ask about ongoing maintenance charges in writing. If you need step free access please let the office know in advance so we can check the route from the street to the front door.""",
    ),
    "education": (
        "Enrol now",
        [
            (
                "/",
                "Synthetic Clay School",
                "Learn pottery in a working studio with small groups and individual feedback. Beginners start with simple bowls before moving on to larger vessels.",
            ),
            (
                "/courses/wheel",
                "Synthetic wheel throwing course",
                "Practise centring clay on a spinning wheel and pulling even walls. Bring an apron and wear closed shoes for the practical exercises.",
            ),
            (
                "/courses/glaze",
                "Synthetic glazing course",
                "Compare transparent and opaque finishes on sample tiles. Learn to mix a test batch safely and record the firing temperature for each piece.",
            ),
            (
                "/schedule",
                "Synthetic class schedule",
                "Morning groups meet every Saturday from ten until noon. Evening workshops take place on Wednesdays after six in the upstairs teaching room.",
            ),
            (
                "/testimonials",
                "Synthetic student testimonials",
                "Fictional student reflection from Robin: I found the trimming demonstration particularly helpful because I could see where to support the rim with my fingers.",
            ),
        ],
        """The studio supplies tools and materials for each session. Please leave time at the end of class to clean your table and return equipment to the shelves. Your tutor will explain how to label unfinished work and where to store it between visits. Finished pieces must cool completely before collection and we will send a message when they are ready. If you miss a session, speak to the coordinator about joining another group for the same topic. We can provide a seated work area on request.""",
    ),
}
