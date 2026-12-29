from typing import TypedDict, List, Dict, Any, Optional

class AgentState(TypedDict):
    # Inputs & Config
    business_details: Dict[str, Any]
    memory: List[Dict[str, Any]]
    brand_logo: str
    media: Dict[str, Any]
    config: Dict[str, Any]
    
    # Execution Outputs
    trend_research: Optional[Dict[str, Any]]
    source_pack: Optional[Dict[str, Any]]
    business_analysis: Optional[Dict[str, Any]]
    strategy: Optional[Dict[str, Any]]
    content_plan: Optional[Dict[str, Any]]
    posts: Optional[List[Dict[str, Any]]]
    reels: Optional[List[Dict[str, Any]]]
    review_report: Optional[Dict[str, Any]]
    creative_assets: Optional[Dict[str, Any]]
    
    # State & Control
    current_agent: str
    next_agent: str
    errors: List[str]
    spend_log: List[Dict[str, Any]]
    execution_logs: List[Dict[str, Any]]
