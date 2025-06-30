"""Main application entry point for the Agentic LOS system."""
import os
import asyncio
from typing import Dict, Any, List
from datetime import datetime
from fastapi import FastAPI, HTTPException, UploadFile, File, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
import structlog

from config import settings
from src.workflow.loan_workflow import LoanUnderwritingWorkflow
from src.models.loan_application import LoanApplication
from src.utils.rag_system import RAGSystem

# Configure structured logging
structlog.configure(
    processors=[
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer()
    ],
    context_class=dict,
    logger_factory=structlog.stdlib.LoggerFactory(),
    wrapper_class=structlog.stdlib.BoundLogger,
    cache_logger_on_first_use=True,
)

logger = structlog.get_logger()

# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="AI-powered Loan Origination System for Business Banking"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global workflow instance
workflow = LoanUnderwritingWorkflow()


# API Models
class LoanApplicationRequest(BaseModel):
    """Request model for loan application submission."""
    company_name: str
    business_registration_number: str = None
    industry_type: str
    years_in_business: int
    number_of_employees: int
    annual_revenue: float
    business_address: str
    business_description: str
    key_management: List[str] = []
    
    # Financial data
    requested_loan_amount: float
    loan_purpose: str
    loan_type: str
    preferred_term_months: int
    collateral_offered: str = None
    collateral_value: float = None
    personal_guarantees: bool = False
    existing_debt: float = None
    monthly_cash_flow: float = None


class WorkflowStatusResponse(BaseModel):
    """Response model for workflow status."""
    workflow_id: str
    status: str
    current_step: str = None
    progress_percentage: float = 0
    estimated_completion_time: str = None
    errors: List[str] = []
    warnings: List[str] = []


class LoanDecisionResponse(BaseModel):
    """Response model for loan decision."""
    workflow_id: str
    decision_status: str
    decision_color: str
    final_credit_score: float
    risk_rating: str
    decision_rationale: str
    key_factors: List[str]
    approved_amount: float = None
    recommended_terms: Dict[str, Any] = None
    conditions: List[str] = []
    processing_time_seconds: float


# API Endpoints

@app.get("/", tags=["Health"])
async def root():
    """Root endpoint - system health check."""
    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "status": "healthy",
        "timestamp": datetime.now().isoformat()
    }


@app.get("/health", tags=["Health"])
async def health_check():
    """Detailed health check endpoint."""
    try:
        # Check RAG system
        rag_system = RAGSystem()
        rag_stats = rag_system.get_collection_stats()
        
        return {
            "status": "healthy",
            "timestamp": datetime.now().isoformat(),
            "components": {
                "api": "healthy",
                "workflow_engine": "healthy",
                "rag_system": "healthy" if not rag_stats.get("error") else "degraded",
                "knowledge_base": rag_stats
            },
            "version": settings.app_version
        }
    except Exception as e:
        logger.error("Health check failed", error=str(e))
        raise HTTPException(status_code=503, detail="Service temporarily unavailable")


@app.post("/applications/submit", tags=["Loan Applications"])
async def submit_loan_application(
    application: LoanApplicationRequest,
    background_tasks: BackgroundTasks
) -> Dict[str, Any]:
    """Submit a new loan application for processing."""
    try:
        # Convert request to internal format
        application_data = {
            "company_details": {
                "company_name": application.company_name,
                "business_registration_number": application.business_registration_number,
                "industry_type": application.industry_type,
                "years_in_business": application.years_in_business,
                "number_of_employees": application.number_of_employees,
                "annual_revenue": application.annual_revenue,
                "business_address": application.business_address,
                "business_description": application.business_description,
                "key_management": application.key_management
            },
            "financial_data": {
                "requested_loan_amount": application.requested_loan_amount,
                "loan_purpose": application.loan_purpose,
                "loan_type": application.loan_type,
                "preferred_term_months": application.preferred_term_months,
                "collateral_offered": application.collateral_offered,
                "collateral_value": application.collateral_value,
                "personal_guarantees": application.personal_guarantees,
                "existing_debt": application.existing_debt,
                "monthly_cash_flow": application.monthly_cash_flow
            },
            "supporting_documents": [],
            "application_date": datetime.now().isoformat()
        }
        
        # Start processing workflow in background
        result = await workflow.process_loan_application(application_data)
        
        return {
            "workflow_id": result["workflow_id"],
            "status": result["status"],
            "message": "Loan application submitted successfully",
            "estimated_processing_time": "5-10 minutes",
            "decision": result.get("loan_decision")
        }
        
    except Exception as e:
        logger.error("Application submission failed", error=str(e))
        raise HTTPException(status_code=400, detail=f"Application processing failed: {str(e)}")


@app.post("/applications/{workflow_id}/documents", tags=["Documents"])
async def upload_documents(
    workflow_id: str,
    files: List[UploadFile] = File(...)
) -> Dict[str, Any]:
    """Upload supporting documents for a loan application."""
    try:
        # Create uploads directory if it doesn't exist
        upload_dir = f"uploads/{workflow_id}"
        os.makedirs(upload_dir, exist_ok=True)
        
        uploaded_files = []
        
        for file in files:
            # Save uploaded file
            file_path = f"{upload_dir}/{file.filename}"
            with open(file_path, "wb") as buffer:
                content = await file.read()
                buffer.write(content)
            
            uploaded_files.append(file_path)
            
        return {
            "workflow_id": workflow_id,
            "uploaded_files": uploaded_files,
            "file_count": len(uploaded_files),
            "message": "Documents uploaded successfully"
        }
        
    except Exception as e:
        logger.error("Document upload failed", workflow_id=workflow_id, error=str(e))
        raise HTTPException(status_code=400, detail=f"Document upload failed: {str(e)}")


@app.get("/applications/{workflow_id}/status", tags=["Loan Applications"])
async def get_application_status(workflow_id: str) -> WorkflowStatusResponse:
    """Get the current status of a loan application."""
    try:
        # In a real implementation, this would query a database or cache
        # For now, return a mock response
        return WorkflowStatusResponse(
            workflow_id=workflow_id,
            status="processing",
            current_step="financial_analysis",
            progress_percentage=65.0,
            estimated_completion_time="3 minutes",
            warnings=["Document quality could be improved"]
        )
        
    except Exception as e:
        logger.error("Status check failed", workflow_id=workflow_id, error=str(e))
        raise HTTPException(status_code=404, detail="Application not found")


@app.get("/applications/{workflow_id}/decision", tags=["Decisions"])
async def get_loan_decision(workflow_id: str) -> Dict[str, Any]:
    """Get the final loan decision for an application."""
    try:
        # In a real implementation, this would query the database
        # For now, return a mock response
        return {
            "workflow_id": workflow_id,
            "decision_status": "approved",
            "decision_color": "GREEN_PASS",
            "final_credit_score": 82.5,
            "risk_rating": "Low Risk",
            "decision_rationale": "Strong financial performance and business fundamentals support approval",
            "key_factors": [
                "Excellent liquidity ratios",
                "Strong revenue growth trend",
                "Low debt-to-equity ratio",
                "Experienced management team"
            ],
            "approved_amount": 750000.0,
            "recommended_terms": {
                "interest_rate": 0.065,
                "term_months": 60,
                "payment_frequency": "monthly",
                "collateral_required": True
            },
            "conditions": [
                "Provide updated financial statements quarterly",
                "Maintain minimum debt service coverage ratio of 1.25"
            ],
            "processing_time_seconds": 324.5
        }
        
    except Exception as e:
        logger.error("Decision retrieval failed", workflow_id=workflow_id, error=str(e))
        raise HTTPException(status_code=404, detail="Decision not found")


@app.post("/system/initialize-knowledge-base", tags=["System"])
async def initialize_knowledge_base() -> Dict[str, Any]:
    """Initialize the RAG knowledge base with loan guidelines."""
    try:
        rag_system = RAGSystem()
        await rag_system.initialize_knowledge_base(settings.rules_path)
        
        stats = rag_system.get_collection_stats()
        
        return {
            "status": "initialized",
            "message": "Knowledge base initialized successfully",
            "stats": stats,
            "timestamp": datetime.now().isoformat()
        }
        
    except Exception as e:
        logger.error("Knowledge base initialization failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Initialization failed: {str(e)}")


@app.get("/system/knowledge-base/search", tags=["System"])
async def search_knowledge_base(
    query: str,
    category: str = None,
    limit: int = 10
) -> Dict[str, Any]:
    """Search the knowledge base for relevant guidelines."""
    try:
        rag_system = RAGSystem()
        
        if category:
            results = await rag_system.get_guidelines_for_category(category)
        else:
            results = await rag_system.retrieve_relevant_context(query, n_results=limit)
        
        return {
            "query": query,
            "category": category,
            "results": results,
            "count": len(results)
        }
        
    except Exception as e:
        logger.error("Knowledge base search failed", query=query, error=str(e))
        raise HTTPException(status_code=400, detail=f"Search failed: {str(e)}")


@app.get("/demo/sample-application", tags=["Demo"])
async def get_sample_application() -> LoanApplicationRequest:
    """Get a sample loan application for testing."""
    return LoanApplicationRequest(
        company_name="Tech Solutions Inc.",
        business_registration_number="12345678",
        industry_type="technology",
        years_in_business=5,
        number_of_employees=25,
        annual_revenue=2500000.0,
        business_address="123 Innovation Drive, Tech City, TC 12345",
        business_description="Software development and IT consulting services for enterprise clients",
        key_management=["John Smith - CEO", "Jane Doe - CTO"],
        requested_loan_amount=750000.0,
        loan_purpose="Equipment purchase and working capital expansion",
        loan_type="term_loan",
        preferred_term_months=60,
        collateral_offered="Equipment and accounts receivable",
        collateral_value=400000.0,
        personal_guarantees=True,
        existing_debt=150000.0,
        monthly_cash_flow=85000.0
    )


@app.post("/demo/process-sample", tags=["Demo"])
async def process_sample_application() -> Dict[str, Any]:
    """Process a sample loan application for demonstration."""
    try:
        # Get sample application
        sample_app = await get_sample_application()
        
        # Submit for processing
        result = await submit_loan_application(sample_app, BackgroundTasks())
        
        return {
            "message": "Sample application processed successfully",
            "sample_data": sample_app.dict(),
            "processing_result": result
        }
        
    except Exception as e:
        logger.error("Sample processing failed", error=str(e))
        raise HTTPException(status_code=500, detail=f"Sample processing failed: {str(e)}")


if __name__ == "__main__":
    # Initialize the knowledge base on startup
    async def startup():
        try:
            logger.info("Starting Agentic LOS system")
            rag_system = RAGSystem()
            await rag_system.initialize_knowledge_base(settings.rules_path)
            logger.info("Knowledge base initialized successfully")
        except Exception as e:
            logger.error("Startup initialization failed", error=str(e))
    
    # Run the startup coroutine
    asyncio.run(startup())
    
    # Start the API server
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8000,
        reload=settings.debug,
        log_level=settings.log_level.lower()
    ) 