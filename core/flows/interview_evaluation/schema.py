from typing import Optional, Dict

from pydantic import BaseModel


class InterviewEvaluationState(BaseModel):

    session_id: Optional[int] = None

    #inputs
    job_title: str = ""
    job_description: str = ""
    required_skills: str = ""
    screening_report: str = ""
    qa_pairs: str = ""

    #Outputs
    evaluation_output: Dict = {}