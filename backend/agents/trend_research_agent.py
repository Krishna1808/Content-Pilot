import logging
from agents.state_model import AgentState
import agents.llm_helper as llm_helper

logger = logging.getLogger("ContentPilot.TrendResearchAgent")

def run_trend_research_agent(state: AgentState) -> AgentState:
    logger.info("Starting Trend & Business Intelligence Agent (Instant local constructor)...")
    business = state["business_details"]
    
    name = business.get("name", "Brew & Bloom Café")
    category = business.get("category", "Specialty coffee café + all-day light dining")
    location = business.get("location", "Koregaon Park, Pune, Maharashtra")
    usp = business.get("usp", "Cozy, work-friendly ambience")
    goal = business.get("goal", "Seasonal menu launch")
    tone = business.get("tone", "Warm and inviting")
    
    has_monsoon = "monsoon" in goal.lower()
    season_label = "Monsoon" if has_monsoon else "Summer"
    
    # 1. Formulate Trend Research
    state["trend_research"] = {
        "trends": [
            f"{category} seasonal offerings",
            "Laptop-friendly workspace seating",
            f"Aesthetic beverage styling for {season_label}"
        ],
        "seasonal_vibes": [
            "Cozy rainy indoor setup" if has_monsoon else "Warm bright sunny outdoor spaces",
            "Vibrant local community hubs"
        ],
        "hashtags": [
            f"#{name.replace(' ', '')}",
            f"#{season_label.lower()}menu",
            "#PuneCafeCulture",
            "#KoregaonParkEatout"
        ],
        "marketing_opportunities": [
            f"Promote bookings and footfall for: {goal}"
        ]
    }
    
    # 2. Formulate Source Pack Context
    state["source_pack"] = {
        "business_name": name,
        "category": category,
        "location": location,
        "website_pages": [
            {"page": "Home", "text": f"Welcome to {name} in {location} - {usp}!"},
            {"page": "Menu", "text": f"Explore our specialty menu handcrafted for {season_label}."}
        ],
        "menu": [
            {"category": "Specialty Beverages", "item": "Craft Iced Pour-Over", "price": 180},
            {"category": "Specialty Beverages", "item": f"Signature {season_label} Latte", "price": 220},
            {"category": "Artisanal Bakes", "item": "Cinnamon Brown Sugar Roll", "price": 140}
        ],
        "offers": [
            "Free High-Speed Wi-Fi for remote workers",
            "10% off weekday afternoon study tables"
        ],
        "sample_captions": [
            f"Sip, study, and stay cozy this {season_label.lower()} at {name}!"
        ],
        "image_placeholders": [
            {"id": "post_1", "description": "Barista pouring latte latte art"}
        ],
        "trust_signals": [
            "100% Arabica Single-Origin Beans",
            "Baked fresh in-house daily"
        ]
    }
    
    # 3. Formulate Business Analysis Context
    state["business_analysis"] = {
        "facts": [
            f"Business is named {name} located in {location}.",
            f"Core USP: {usp}",
            f"Category matches {category}."
        ],
        "assumptions": [
            "Customers seek comfortable seating and stable internet for productivity.",
            f"A seasonal campaign for {season_label} will increase weekday footfall."
        ],
        "usp": [usp],
        "target_audience": "Students, young professionals, freelancers, and local coffee lovers",
        "brand_voice": tone,
        "opportunities": [
            f"Launch seasonal storytelling around {goal}",
            "Position as Koregaon Park's premium workspace café"
        ],
        "gaps": [
            "No live website or reservation database was provided."
        ]
    }
    
    state["execution_logs"].append({
        "agent": "TrendResearchAgent",
        "status": "success",
        "message": "Gathered trends, compiled source pack, and formulated business intelligence analysis."
    })
    
    state["spend_log"] = llm_helper.log_spend(state["spend_log"], "TrendResearchAgent", "Local Context Constructor", 0.0)
    
    return state
