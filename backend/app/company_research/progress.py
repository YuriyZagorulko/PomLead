from __future__ import annotations

STAGE_COLLECTING = "collecting_companies"
STAGE_RESOLVING = "resolving_websites"
STAGE_FETCHING = "fetching_public_info"
STAGE_ANALYZING = "analyzing_profiles"
STAGE_ICP = "evaluating_icp"
STAGE_SAVING = "saving_results"
STAGE_COMPLETED = "completed"
STAGE_FAILED = "failed"

TERMINAL = {STAGE_COMPLETED, STAGE_FAILED}

STAGE_LABELS = {
    STAGE_COLLECTING: "Collecting unique companies",
    STAGE_RESOLVING: "Resolving company websites",
    STAGE_FETCHING: "Fetching public information",
    STAGE_ANALYZING: "Analyzing company profiles",
    STAGE_ICP: "Evaluating ICP fit",
    STAGE_SAVING: "Saving research results",
    STAGE_COMPLETED: "Completed",
    STAGE_FAILED: "Failed",
}
