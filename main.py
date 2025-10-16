#!/usr/bin/env python3
"""
FastAPI Application for SQL Generation and Execution

This application provides a complete user journey for:
1. Upload tables
2. Generate schema analysis
3. Generate field descriptions
4. Edit descriptions
5. Generate SQL from natural language
6. Edit and save SQL queries
7. Browse past queries
8. Execute queries and view results

Author: AI Assistant
Date: 2025
"""

from fastapi import FastAPI, File, UploadFile, HTTPException, Form, Depends
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
import os
import shutil
import json
from pathlib import Path
import pandas as pd
from datetime import datetime
import subprocess
import sys
import shutil

# Import our custom modules
from schema_analyser import SchemaAnalyzer, RunManager
from description_agent import DescriptionAgent
from sql_writer import SQLWriterAgent
from executor import SQLExecutor
from sql_reqwriter import SQLReqWriterAgent
from config import openai_api_key

app = FastAPI(title="SQL Generation API", version="1.0.0")

# CORS middleware
# Allow specific origins from env var ALLOWED_ORIGINS or default to Vercel + localhost
origins_env = os.getenv("ALLOWED_ORIGINS") or 'http://localhost:3000'
if origins_env:
    allowed_origins = [o.strip() for o in origins_env.split(",") if o.strip()]
else:
    allowed_origins = [
        "https://controls-development-agent-frontend.vercel.app",
        "https://codeassist.tngrm.ai/",
        "http://localhost:3000",
    ]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/env-check")
async def env_check():
    """Return safe environment-related info for diagnostics (no secrets)."""
    try:
        allowed = allowed_origins
        backend_env = {
            "python_version": sys.version.split(" ")[0] if 'version' in dir(sys) else "unknown",
            "allowed_origins": allowed,
            "openai_api_key_present": bool(os.getenv("OPENAI_API_KEY")),
            "app_version": "1.0.0"
        }
        return backend_env
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Pydantic models
class TableUploadResponse(BaseModel):
    message: str
    run_id: str
    files_uploaded: List[str]

class SchemaAnalysisResponse(BaseModel):
    message: str
    run_id: str
    files_processed: List[str]
    analysis_files: List[str]

class DescriptionResponse(BaseModel):
    message: str
    run_id: str
    description_files: List[str]

class QueryGenerationResponse(BaseModel):
    message: str
    query_id: str
    sql_query: str
    commentary: str

class QueryExecutionResponse(BaseModel):
    message: str
    result_file: str
    row_count: int
    column_count: int

class RunInfo(BaseModel):
    run_id: str
    created_at: str
    files_uploaded: List[str]
    analysis_files: List[str]
    description_files: List[str]
    queries: List[Dict[str, Any]]
    executions: List[Dict[str, Any]]

# Global variables
current_run_id = None
runs_dir = Path("analysis_runs")

# Ensure runs directory exists
runs_dir.mkdir(exist_ok=True)

@app.get("/", response_class=HTMLResponse)
async def read_root():
    """Serve the main HTML page"""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>SQL Generation System</title>
        <style>
            body { font-family: Arial, sans-serif; margin: 20px; }
            .container { max-width: 1200px; margin: 0 auto; }
            .step { margin: 20px 0; padding: 20px; border: 1px solid #ddd; border-radius: 5px; }
            .step h3 { color: #333; margin-top: 0; }
            button { padding: 10px 20px; margin: 5px; background: #007bff; color: white; border: none; border-radius: 3px; cursor: pointer; }
            button:hover { background: #0056b3; }
            input[type="file"] { margin: 10px 0; }
            textarea { width: 100%; height: 100px; margin: 10px 0; }
            .result { background: #f8f9fa; padding: 10px; margin: 10px 0; border-radius: 3px; }
            .query-item { margin: 10px 0; padding: 10px; border: 1px solid #eee; border-radius: 3px; }
            .sql-query { background: #f8f9fa; padding: 10px; font-family: monospace; white-space: pre-wrap; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>SQL Generation System</h1>
            <div id="currentRunInfo" class="result" style="background: #e7f3ff; border: 1px solid #b3d9ff; margin-bottom: 20px;"></div>
            
            <!-- Step 0: Load Previous Run -->
            <div class="step">
                <h3>Step 0: Load Previous Run (Optional)</h3>
                <button onclick="loadPreviousRuns()">Load Previous Runs</button>
                <div id="previousRunsList"></div>
                <div id="loadRunResult" class="result"></div>
            </div>
            
            <!-- Step 1: Upload Tables -->
            <div class="step">
                <h3>Step 1: Upload Tables</h3>
                <input type="file" id="fileInput" multiple accept=".csv">
                <button onclick="uploadFiles()">Upload Files</button>
                <div id="uploadResult" class="result"></div>
            </div>
            
            <!-- Step 2: Generate Schema Analysis -->
            <div class="step">
                <h3>Step 2: Generate Schema Analysis</h3>
                <button onclick="generateSchema()">Generate Schema for All Tables</button>
                <div id="schemaResult" class="result"></div>
            </div>
            
            <!-- Step 3: Generate Descriptions -->
            <div class="step">
                <h3>Step 3: Generate Field Descriptions</h3>
                <button onclick="generateDescriptions()">Generate Descriptions for All Tables</button>
                <div id="descriptionResult" class="result"></div>
            </div>
            
            <!-- Step 4: Edit Descriptions -->
            <div class="step">
                <h3>Step 4: Edit Descriptions</h3>
                <button onclick="loadDescriptions()">Load Descriptions</button>
                <div id="descriptionsList"></div>
            </div>
            
            <!-- Step 5: Generate SQL Query -->
            <div class="step">
                <h3>Step 5: Generate SQL Query</h3>
                <textarea id="userQuery" placeholder="Enter your natural language query here..."></textarea>
                <button onclick="generateQuery()">Generate SQL</button>
                <div id="queryResult" class="result"></div>
            </div>
            
            <!-- Step 6: Edit and Save SQL -->
            <div class="step">
                <h3>Step 6: Edit and Save SQL Query</h3>
                <textarea id="sqlQuery" placeholder="SQL query will appear here..."></textarea>
                <button onclick="saveQuery()">Save Query</button>
                <div id="saveResult" class="result"></div>
            </div>
            
            <!-- Step 6.5: Modify Existing Query -->
            <div class="step">
                <h3>Step 6.5: Modify Existing Query</h3>
                <select id="modifyQuerySelect" onchange="loadQueryForModification()">
                    <option value="">Select a query to modify...</option>
                </select>
                <textarea id="modifyInstructions" placeholder="Enter additional instructions to modify the selected query..."></textarea>
                <button onclick="modifyQuery()">Modify Query</button>
                <div id="modifyResult" class="result"></div>
            </div>
            
            <!-- Step 7: Browse Past Queries -->
            <div class="step">
                <h3>Step 7: Browse Past Queries</h3>
                <button onclick="loadQueries()">Load Past Queries</button>
                <div id="queriesList"></div>
            </div>
            
            <!-- Step 8: Execute Query -->
            <div class="step">
                <h3>Step 8: Execute Query</h3>
                <button onclick="executeQuery()">Execute Selected Query</button>
                <div id="executionResult" class="result"></div>
            </div>
        </div>

        <script>
            let currentRunId = null;
            let currentQueryId = null;

            function updateCurrentRunDisplay() {
                if (currentRunId) {
                    document.getElementById('currentRunInfo').innerHTML = 
                        `<strong>Current Run:</strong> ${currentRunId} <button onclick="loadPreviousRuns()">Change Run</button>`;
                } else {
                    document.getElementById('currentRunInfo').innerHTML = 
                        '<strong>No run loaded.</strong> Upload files or load a previous run to get started.';
                }
            }

            async function uploadFiles() {
                const fileInput = document.getElementById('fileInput');
                const files = fileInput.files;
                
                if (files.length === 0) {
                    alert('Please select files to upload');
                    return;
                }

                const formData = new FormData();
                for (let file of files) {
                    formData.append('files', file);
                }

                try {
                    const response = await fetch('/upload-tables', {
                        method: 'POST',
                        body: formData
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        currentRunId = result.run_id;
                        updateCurrentRunDisplay();
                        document.getElementById('uploadResult').innerHTML = 
                            `<strong>Success:</strong> ${result.message}<br>Run ID: ${result.run_id}<br>Files: ${result.files_uploaded.join(', ')}`;
                    } else {
                        document.getElementById('uploadResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('uploadResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function generateSchema() {
                if (!currentRunId) {
                    alert('Please upload files first');
                    return;
                }

                try {
                    const response = await fetch(`/generate-schema/${currentRunId}`, {
                        method: 'POST'
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        document.getElementById('schemaResult').innerHTML = 
                            `<strong>Success:</strong> ${result.message}<br>Files: ${result.analysis_files.join(', ')}`;
                    } else {
                        document.getElementById('schemaResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('schemaResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function generateDescriptions() {
                if (!currentRunId) {
                    alert('Please generate schema first');
                    return;
                }

                try {
                    const response = await fetch(`/generate-descriptions/${currentRunId}`, {
                        method: 'POST'
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        document.getElementById('descriptionResult').innerHTML = 
                            `<strong>Success:</strong> ${result.message}<br>Files: ${result.description_files.join(', ')}`;
                    } else {
                        document.getElementById('descriptionResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('descriptionResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function loadDescriptions() {
                if (!currentRunId) {
                    alert('Please generate descriptions first');
                    return;
                }

                try {
                    const response = await fetch(`/get-descriptions/${currentRunId}`);
                    const descriptions = await response.json();
                    
                    let html = '<h4>Available Description Files:</h4>';
                    for (let desc of descriptions) {
                        html += `<div class="query-item">
                            <strong>${desc.filename}</strong><br>
                            <button onclick="editDescription('${desc.filename}')">Edit</button>
                            <button onclick="downloadDescription('${desc.filename}')">Download</button>
                        </div>`;
                    }
                    document.getElementById('descriptionsList').innerHTML = html;
                } catch (error) {
                    document.getElementById('descriptionsList').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function generateQuery() {
                const userQuery = document.getElementById('userQuery').value;
                if (!userQuery || !currentRunId) {
                    alert('Please enter a query and ensure you have uploaded files');
                    return;
                }

                try {
                    const response = await fetch(`/generate-query/${currentRunId}`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ query: userQuery })
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        currentQueryId = result.query_id;
                        document.getElementById('sqlQuery').value = result.sql_query;
                        document.getElementById('queryResult').innerHTML = 
                            `<strong>SQL Generated:</strong><br><div class="sql-query">${result.sql_query}</div><br><strong>Commentary:</strong><br>${result.commentary}`;
                    } else {
                        document.getElementById('queryResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('queryResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function saveQuery() {
                const sqlQuery = document.getElementById('sqlQuery').value;
                if (!sqlQuery || !currentRunId) {
                    alert('Please enter a SQL query');
                    return;
                }

                try {
                    const response = await fetch(`/save-query/${currentRunId}`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ sql_query: sqlQuery })
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        currentQueryId = result.query_id;
                        document.getElementById('saveResult').innerHTML = 
                            `<strong>Success:</strong> ${result.message}<br>Query ID: ${result.query_id}`;
                    } else {
                        document.getElementById('saveResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('saveResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function loadQueries() {
                if (!currentRunId) {
                    alert('Please upload files first');
                    return;
                }

                try {
                    const response = await fetch(`/get-queries/${currentRunId}`);
                    const queries = await response.json();
                    
                    let html = '<h4>Available Queries:</h4>';
                    let selectHtml = '<option value="">Select a query to modify...</option>';
                    
                    for (let query of queries) {
                        html += `<div class="query-item">
                            <strong>Query ${query.query_id}:</strong> ${query.user_query}<br>
                            <div class="sql-query">${query.sql_query}</div>
                            <button onclick="selectQuery('${query.query_id}')">Select</button>
                            <button onclick="downloadQuery('${query.query_id}')">Download</button>
                        </div>`;
                        
                        selectHtml += `<option value="${query.query_id}">${query.query_id}: ${query.user_query}</option>`;
                    }
                    
                    document.getElementById('queriesList').innerHTML = html;
                    document.getElementById('modifyQuerySelect').innerHTML = selectHtml;
                } catch (error) {
                    document.getElementById('queriesList').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function loadQueryForModification() {
                const queryId = document.getElementById('modifyQuerySelect').value;
                if (!queryId) return;

                try {
                    const response = await fetch(`/get-queries/${currentRunId}`);
                    const queries = await response.json();
                    const query = queries.find(q => q.query_id === queryId);
                    
                    if (query) {
                        document.getElementById('modifyInstructions').value = 
                            `Modify this query: "${query.user_query}"\n\nCurrent SQL:\n${query.sql_query}\n\nAdditional instructions: `;
                    }
                } catch (error) {
                    console.error('Error loading query:', error);
                }
            }

            async function modifyQuery() {
                const queryId = document.getElementById('modifyQuerySelect').value;
                const instructions = document.getElementById('modifyInstructions').value;
                
                if (!queryId || !instructions || !currentRunId) {
                    alert('Please select a query and enter modification instructions');
                    return;
                }

                try {
                    const response = await fetch(`/modify-query/${currentRunId}/${queryId}`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ instructions: instructions })
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        document.getElementById('modifyResult').innerHTML = 
                            `<strong>Success:</strong> ${result.message}<br>
                            <strong>Modified SQL:</strong><br>
                            <div class="sql-query">${result.modified_sql_query}</div><br>
                            <strong>Changes Made:</strong><br>${result.changes_made}<br>
                            <strong>Commentary:</strong><br>${result.commentary}`;
                        
                        // Refresh queries list to show the new query
                        loadQueries();
                    } else {
                        document.getElementById('modifyResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('modifyResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function executeQuery() {
                if (!currentQueryId || !currentRunId) {
                    alert('Please select a query first');
                    return;
                }

                try {
                    const response = await fetch(`/execute-query/${currentRunId}/${currentQueryId}`, {
                        method: 'POST'
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        document.getElementById('executionResult').innerHTML = 
                            `<strong>Success:</strong> ${result.message}<br>Result: ${result.result_file}<br>Rows: ${result.row_count}, Columns: ${result.column_count}<br><button onclick="downloadResult('${result.result_file}')">Download Results</button>`;
                    } else {
                        document.getElementById('executionResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('executionResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            function selectQuery(queryId) {
                currentQueryId = queryId;
                alert(`Query ${queryId} selected for execution`);
            }

            function editDescription(filename) {
                alert(`Edit functionality for ${filename} - To be implemented`);
            }

            function downloadDescription(filename) {
                window.open(`/download-description/${currentRunId}/${filename}`, '_blank');
            }

            function downloadQuery(queryId) {
                window.open(`/download-query/${currentRunId}/${queryId}`, '_blank');
            }

            function downloadResult(resultFile) {
                window.open(`/download-result/${currentRunId}/${resultFile}`, '_blank');
            }

            async function loadPreviousRuns() {
                try {
                    const response = await fetch('/get-runs');
                    const runs = await response.json();
                    
                    if (runs.length === 0) {
                        document.getElementById('previousRunsList').innerHTML = 
                            '<p>No previous runs found.</p>';
                        return;
                    }
                    
                    let html = '<h4>Previous Runs:</h4><div style="max-height: 300px; overflow-y: auto;">';
                    for (let run of runs) {
                        html += `<div class="query-item">
                            <strong>${run.run_id}</strong><br>
                            <small>Created: ${run.created_at}</small><br>
                            <small>Files: ${run.files_uploaded}, Queries: ${run.queries_count}, Executions: ${run.executions_count}</small><br>
                            <button onclick="loadRun('${run.run_id}')">Load This Run</button>
                        </div>`;
                    }
                    html += '</div>';
                    document.getElementById('previousRunsList').innerHTML = html;
                } catch (error) {
                    document.getElementById('previousRunsList').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            async function loadRun(runId) {
                try {
                    const response = await fetch(`/load-run/${runId}`, {
                        method: 'POST'
                    });
                    const result = await response.json();
                    
                    if (response.ok) {
                        currentRunId = runId;
                        updateCurrentRunDisplay();
                        document.getElementById('loadRunResult').innerHTML = 
                            `<strong>Success:</strong> ${result.message}<br>Run ID: ${result.run_id}`;
                        
                        // Auto-load queries and descriptions for this run
                        loadQueries();
                        loadDescriptions();
                    } else {
                        document.getElementById('loadRunResult').innerHTML = 
                            `<strong>Error:</strong> ${result.detail}`;
                    }
                } catch (error) {
                    document.getElementById('loadRunResult').innerHTML = 
                        `<strong>Error:</strong> ${error.message}`;
                }
            }

            // Initialize display when page loads
            window.onload = function() {
                updateCurrentRunDisplay();
            };
        </script>
    </body>
    </html>
    """

# API Endpoints

@app.post("/upload-tables", response_model=TableUploadResponse)
async def upload_tables(files: List[UploadFile] = File(...), run_id: Optional[str] = Form(None)):
    """Upload CSV files to a run (create new run if run_id not provided)"""
    global current_run_id
    
    try:
        # Use existing run or create new one
        if run_id and (runs_dir / run_id).exists():
            # Add files to existing run
            existing_run_path = runs_dir / run_id
            input_dir = existing_run_path / "input"
            input_dir.mkdir(parents=True, exist_ok=True)
            run_id_to_use = run_id
        else:
            # Create new run
            run_manager = RunManager()
            run_id_to_use = run_manager.create_new_run()
            run_path = runs_dir / run_id_to_use
            input_dir = run_path / "input"
            input_dir.mkdir(parents=True, exist_ok=True)
        
        current_run_id = run_id_to_use
        
        # Save uploaded files
        uploaded_files = []
        run_path = runs_dir / run_id_to_use
        
        for file in files:
            if not file.filename.endswith('.csv'):
                raise HTTPException(status_code=400, detail=f"File {file.filename} is not a CSV file")
            
            file_path = input_dir / file.filename
            with open(file_path, "wb") as buffer:
                shutil.copyfileobj(file.file, buffer)
            
            uploaded_files.append(file.filename)
        
        # Get all files in the run (including previously uploaded ones)
        all_files = [f.name for f in input_dir.glob("*.csv")]
        
        return TableUploadResponse(
            message=f"Successfully uploaded {len(files)} files to run {run_id_to_use}",
            run_id=run_id_to_use,
            files_uploaded=all_files  # Return all files, not just the new ones
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/preview-table/{run_id}/{table_name}")
async def preview_table(run_id: str, table_name: str, limit: int = 50):
    """Return a preview of raw CSV rows for a given table in a run."""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")

        input_file = run_path / "input" / f"{table_name}.csv"
        if not input_file.exists():
            # Also check for original uploaded filename variant
            alt = list((run_path / "input").glob(f"{table_name}*.csv"))
            if not alt:
                raise HTTPException(status_code=404, detail="Table CSV not found")
            input_file = alt[0]

        # Read a limited number of rows for preview
        df = pd.read_csv(input_file, nrows=max(1, limit))

        # Replace NaN with None for JSON
        def clean_nan_values(obj):
            if isinstance(obj, dict):
                return {k: clean_nan_values(v) for k, v in obj.items()}
            elif isinstance(obj, list):
                return [clean_nan_values(item) for item in obj]
            elif pd.isna(obj) or (isinstance(obj, float) and (obj != obj)):
                return None
            else:
                return obj

        data = clean_nan_values(df.to_dict('records'))
        return {
            "columns": df.columns.tolist(),
            "rows": data,
            "row_count": len(data)
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate-schema/{run_id}", response_model=SchemaAnalysisResponse)
async def generate_schema(run_id: str):
    """Generate schema analysis for all tables in the run"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        # Run schema analyzer
        analyzer = SchemaAnalyzer()
        analyzer.run_manager = RunManager()
        analyzer.run_manager.current_run_dir = run_path
        
        # Analyze all files in input directory
        input_dir = run_path / "input"
        csv_files = list(input_dir.glob("*.csv"))
        
        if not csv_files:
            raise HTTPException(status_code=400, detail="No CSV files found in input directory")
        
        # Process each file
        for csv_file in csv_files:
            analyzer.analyze_file(str(csv_file))
        
        # Export results
        exported_files = analyzer.export_for_llm()
        
        return SchemaAnalysisResponse(
            message=f"Schema analysis completed for {len(csv_files)} files",
            run_id=run_id,
            files_processed=[f.name for f in csv_files],
            analysis_files=[Path(f).name for f in exported_files]
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate-descriptions/{run_id}", response_model=DescriptionResponse)
async def generate_descriptions(run_id: str):
    """Generate field descriptions for all tables in the run"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        # Run description agent
        agent = DescriptionAgent(openai_api_key, batch_size=5)
        agent.run_folder(str(run_path))
        
        # Get description files
        descriptions_dir = run_path / "descriptions"
        description_files = [f.name for f in descriptions_dir.glob("*.csv")] if descriptions_dir.exists() else []
        
        return DescriptionResponse(
            message=f"Descriptions generated for {len(description_files)} files",
            run_id=run_id,
            description_files=description_files
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/get-descriptions/{run_id}")
async def get_descriptions(run_id: str):
    """Get list of description files for a run"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        descriptions_dir = run_path / "descriptions"
        if not descriptions_dir.exists():
            return []
        
        descriptions = []
        for desc_file in descriptions_dir.glob("*.csv"):
            descriptions.append({
                "filename": desc_file.name,
                "path": str(desc_file),
                "size": desc_file.stat().st_size
            })
        
        return descriptions
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/get-schema-analysis/{run_id}")
async def get_schema_analysis(run_id: str):
    """Get detailed schema analysis data for all tables in a run"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        tables_data = {}
        
        # First try to get description files (which contain both schema analysis and descriptions)
        descriptions_dir = run_path / "descriptions"
        if descriptions_dir.exists():
            for desc_file in descriptions_dir.glob("*_with_descriptions.csv"):
                try:
                    # Read the CSV file
                    df = pd.read_csv(desc_file)
                    
                    # Extract table name from filename
                    table_name = desc_file.stem.replace('_with_descriptions', '').replace('schema_analysis_', '')
                    
                    # Convert DataFrame to list of dictionaries and handle NaN values
                    table_data = df.to_dict('records')
                    
                    # Replace NaN values with None for JSON serialization
                    def clean_nan_values(obj):
                        if isinstance(obj, dict):
                            return {k: clean_nan_values(v) for k, v in obj.items()}
                        elif isinstance(obj, list):
                            return [clean_nan_values(item) for item in obj]
                        elif pd.isna(obj) or (isinstance(obj, float) and (obj != obj)):  # Check for NaN
                            return None
                        else:
                            return obj
                    
                    table_data = clean_nan_values(table_data)
                    tables_data[table_name] = table_data
                    
                except Exception as e:
                    print(f"Error reading description file {desc_file}: {e}")
                    continue
        
        # If no description files found, try to get schema analysis files from output directory
        if not tables_data:
            output_dir = run_path / "output"
            if output_dir.exists():
                for schema_file in output_dir.glob("schema_analysis_*.csv"):
                    try:
                        # Read the CSV file
                        df = pd.read_csv(schema_file)
                        
                        # Extract table name from filename
                        table_name = schema_file.stem.replace('schema_analysis_', '')
                        
                        # Convert DataFrame to list of dictionaries and handle NaN values
                        table_data = df.to_dict('records')
                        
                        # Replace NaN values with None for JSON serialization
                        def clean_nan_values(obj):
                            if isinstance(obj, dict):
                                return {k: clean_nan_values(v) for k, v in obj.items()}
                            elif isinstance(obj, list):
                                return [clean_nan_values(item) for item in obj]
                            elif pd.isna(obj) or (isinstance(obj, float) and (obj != obj)):  # Check for NaN
                                return None
                            else:
                                return obj
                        
                        table_data = clean_nan_values(table_data)
                        tables_data[table_name] = table_data
                        
                    except Exception as e:
                        print(f"Error reading schema file {schema_file}: {e}")
                        continue
        
        if not tables_data:
            raise HTTPException(status_code=404, detail="No analysis data found. Please run schema analysis first.")
        
        # Debug: Check for any remaining NaN values before JSON serialization
        import json
        try:
            # Test JSON serialization
            json.dumps(tables_data)
        except ValueError as e:
            print(f"JSON serialization error: {e}")
            print("Checking for remaining NaN values...")
            
            def find_nan_values(obj, path=""):
                if isinstance(obj, dict):
                    for k, v in obj.items():
                        find_nan_values(v, f"{path}.{k}")
                elif isinstance(obj, list):
                    for i, item in enumerate(obj):
                        find_nan_values(item, f"{path}[{i}]")
                elif pd.isna(obj) or (isinstance(obj, float) and (obj != obj)):
                    print(f"Found NaN at path: {path}")
            
            find_nan_values(tables_data)
            raise HTTPException(status_code=500, detail=f"Data contains invalid values: {str(e)}")
        
        return {
            "run_id": run_id,
            "tables": tables_data
        }
    
    except Exception as e:
        print(f"Error in get_schema_analysis: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.put("/update-field-description/{run_id}")
async def update_field_description(run_id: str, request: Dict[str, Any]):
    """Update a specific field description"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        table_name = request.get("table_name")
        field_name = request.get("field_name")
        new_description = request.get("description")
        
        if not all([table_name, field_name, new_description is not None]):
            raise HTTPException(status_code=400, detail="table_name, field_name, and description are required")
        
        # Find the description file
        descriptions_dir = run_path / "descriptions"
        desc_file = descriptions_dir / f"schema_analysis_{table_name}_with_descriptions.csv"
        
        if not desc_file.exists():
            raise HTTPException(status_code=404, detail="Description file not found")
        
        # Read the CSV file
        df = pd.read_csv(desc_file)
        
        # Update the description for the specific field
        field_mask = df['column_name'] == field_name
        if not field_mask.any():
            raise HTTPException(status_code=404, detail="Field not found")
        
        df.loc[field_mask, 'description'] = new_description
        
        # Save the updated CSV
        df.to_csv(desc_file, index=False)
        
        return {
            "message": "Description updated successfully",
            "table_name": table_name,
            "field_name": field_name,
            "new_description": new_description
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/generate-query/{run_id}", response_model=QueryGenerationResponse)
async def generate_query(run_id: str, request: Dict[str, Any]):
    """Generate SQL query from natural language"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        user_query = request.get("query")
        context_tables = request.get("context_tables", [])
        
        if not user_query:
            raise HTTPException(status_code=400, detail="Query is required")
        
        # Run SQL writer with context tables
        agent = SQLWriterAgent(openai_api_key)
        result = agent.run(str(run_path), user_query)
        
        if not result:
            raise HTTPException(status_code=500, detail="Failed to generate query")
        
        # Get the generated query file
        queries_dir = run_path / "queries"
        query_files = list(queries_dir.glob("query*.json"))
        latest_query = max(query_files, key=lambda x: x.stat().st_mtime) if query_files else None
        
        query_id = latest_query.stem if latest_query else "unknown"
        
        return QueryGenerationResponse(
            message="SQL query generated successfully",
            query_id=query_id,
            sql_query=result["sql_query"],
            commentary=result["commentary"]
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/save-query/{run_id}")
async def save_query(run_id: str, request: Dict[str, str]):
    """Save a custom SQL query"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        sql_query = request.get("sql_query")
        if not sql_query:
            raise HTTPException(status_code=400, detail="SQL query is required")
        
        # Create queries directory
        queries_dir = run_path / "queries"
        queries_dir.mkdir(exist_ok=True)
        
        # Get next query number
        existing_queries = list(queries_dir.glob("query*.json"))
        next_query_num = len(existing_queries) + 1
        
        # Create query data
        query_data = {
            "timestamp": datetime.now().isoformat(),
            "user_query": "Custom SQL Query",
            "sql_query": sql_query,
            "commentary": "Manually created SQL query",
            "metadata": {
                "generated_by": "User",
                "model": "manual"
            }
        }
        
        # Save query file
        query_file = queries_dir / f"query{next_query_num}.json"
        with open(query_file, 'w', encoding='utf-8') as f:
            json.dump(query_data, f, indent=2, ensure_ascii=False)
        
        return {
            "message": "Query saved successfully",
            "query_id": f"query{next_query_num}",
            "file": str(query_file)
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/get-queries/{run_id}")
async def get_queries(run_id: str):
    """Get list of queries for a run"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        queries_dir = run_path / "queries"
        if not queries_dir.exists():
            return []
        
        queries = []
        for query_file in queries_dir.glob("query*.json"):
            with open(query_file, 'r', encoding='utf-8') as f:
                query_data = json.load(f)
            
            queries.append({
                "query_id": query_file.stem,
                "user_query": query_data.get("user_query", "Unknown"),
                "sql_query": query_data.get("sql_query", ""),
                "commentary": query_data.get("commentary", ""),
                "timestamp": query_data.get("timestamp", ""),
                "filename": query_file.name
            })
        
        return queries
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/execute-query/{run_id}/{query_id}", response_model=QueryExecutionResponse)
async def execute_query(run_id: str, query_id: str):
    """Execute a specific query"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        # Check if query file exists
        query_file_path = run_path / "queries" / f"{query_id}.json"
        if not query_file_path.exists():
            raise HTTPException(status_code=404, detail=f"Query file {query_id}.json not found")
        
        # Run executor
        executor = SQLExecutor()
        executor.execute_single_query(str(run_path), f"{query_id}.json")
        
        # Get result file
        results_dir = run_path / "results"
        result_files = list(results_dir.glob("output_*.csv"))
        if not result_files:
            raise HTTPException(status_code=500, detail="No result file generated")
        
        # Get the latest result file
        latest_result = max(result_files, key=lambda x: x.stat().st_mtime)
        
        # Read result to get row/column count
        df = pd.read_csv(latest_result)
        
        return QueryExecutionResponse(
            message="Query executed successfully",
            result_file=latest_result.name,
            row_count=len(df),
            column_count=len(df.columns)
        )
    
    except Exception as e:
        print(f"Error executing query: {e}")  # Debug print
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/modify-query/{run_id}/{query_id}")
async def modify_query(run_id: str, query_id: str, request: Dict[str, str]):
    """Modify an existing query based on additional instructions"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        additional_instructions = request.get("instructions")
        if not additional_instructions:
            raise HTTPException(status_code=400, detail="Additional instructions are required")
        
        # Run SQL requirement writer
        agent = SQLReqWriterAgent(openai_api_key)
        result = agent.run(str(run_path), query_id, additional_instructions)
        
        if not result:
            raise HTTPException(status_code=500, detail="Failed to modify query")
        
        return {
            "message": "Query modified successfully",
            "modified_sql_query": result["modified_sql_query"],
            "commentary": result["commentary"],
            "changes_made": result["changes_made"],
            "new_query_file": result["new_query_file"]
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# Download endpoints
@app.get("/download-description/{run_id}/{filename}")
async def download_description(run_id: str, filename: str):
    """Download a description file"""
    file_path = runs_dir / run_id / "descriptions" / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(file_path, filename=filename)

@app.get("/download-query/{run_id}/{query_id}")
async def download_query(run_id: str, query_id: str):
    """Download a query file"""
    file_path = runs_dir / run_id / "queries" / f"{query_id}.json"
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(file_path, filename=f"{query_id}.json")

@app.get("/download-result/{run_id}/{filename}")
async def download_result(run_id: str, filename: str):
    """Download a result file"""
    file_path = runs_dir / run_id / "results" / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="File not found")
    return FileResponse(file_path, filename=filename)

@app.get("/get-run-info/{run_id}")
async def get_run_info(run_id: str):
    """Get complete run information"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        run_info_file = run_path / "run_info.json"
        if not run_info_file.exists():
            return {"run_id": run_id, "status": "No run info available"}
        
        with open(run_info_file, 'r', encoding='utf-8') as f:
            run_info = json.load(f)
        
        return run_info
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/get-runs")
async def get_runs():
    """Get list of all available runs"""
    try:
        if not runs_dir.exists():
            return []
        
        runs = []
        for run_dir in runs_dir.iterdir():
            if run_dir.is_dir() and run_dir.name.startswith('run_'):
                run_info_file = run_dir / "run_info.json"
                
                run_data = {
                    "run_id": run_dir.name,
                    "created_at": "Unknown",
                    "status": "Unknown",
                    "files_uploaded": 0,
                    "queries_count": 0,
                    "executions_count": 0
                }
                
                if run_info_file.exists():
                    try:
                        with open(run_info_file, 'r', encoding='utf-8') as f:
                            info = json.load(f)
                        
                        run_data.update({
                            "created_at": info.get('created_at', 'Unknown'),
                            "status": info.get('status', 'Unknown'),
                            "files_uploaded": len(info.get('files_processed', [])),
                            "queries_count": len(info.get('queries', [])),
                            "executions_count": len(info.get('executions', []))
                        })
                    except:
                        pass
                
                runs.append(run_data)
        
        # Sort by creation time (newest first)
        runs.sort(key=lambda x: x['created_at'], reverse=True)
        
        return runs
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/load-run/{run_id}")
async def load_run(run_id: str):
    """Load a specific run and set it as current"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        # Get run info
        run_info_file = run_path / "run_info.json"
        if not run_info_file.exists():
            raise HTTPException(status_code=404, detail="Run info not found")
        
        with open(run_info_file, 'r', encoding='utf-8') as f:
            run_info = json.load(f)
        
        # Set as current run
        global current_run_id
        current_run_id = run_id
        
        return {
            "message": f"Run {run_id} loaded successfully",
            "run_id": run_id,
            "run_info": run_info
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

# New endpoints for Chat Query page

@app.get("/get-tables/{run_id}")
async def get_tables(run_id: str):
    """Get list of tables for a run with description status"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        # Get tables from input directory
        input_dir = run_path / "input"
        if not input_dir.exists():
            return []
        
        tables = []
        for csv_file in input_dir.glob("*.csv"):
            table_name = csv_file.stem
            
            # Check if descriptions exist
            descriptions_dir = run_path / "descriptions"
            has_descriptions = False
            if descriptions_dir.exists():
                desc_file = descriptions_dir / f"schema_analysis_{table_name}_with_descriptions.csv"
                has_descriptions = desc_file.exists()
            
            tables.append({
                "name": table_name,
                "hasDescriptions": has_descriptions
            })
        
        return tables
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/get-chat-history/{run_id}")
async def get_chat_history(run_id: str):
    """Get chat history for a run"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        chat_history_file = run_path / "chat_history.json"
        if not chat_history_file.exists():
            return []
        
        with open(chat_history_file, 'r', encoding='utf-8') as f:
            chat_history = json.load(f)
        
        return chat_history
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/save-chat-message/{run_id}")
async def save_chat_message(run_id: str, message: Dict[str, Any]):
    """Save a chat message to history"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        chat_history_file = run_path / "chat_history.json"
        
        # Load existing history or create new
        if chat_history_file.exists():
            with open(chat_history_file, 'r', encoding='utf-8') as f:
                chat_history = json.load(f)
        else:
            chat_history = []
        
        # Add new message
        chat_history.insert(0, message)  # Add to beginning for newest first
        
        # Keep only last 50 messages
        chat_history = chat_history[:50]
        
        # Save updated history
        with open(chat_history_file, 'w', encoding='utf-8') as f:
            json.dump(chat_history, f, indent=2, ensure_ascii=False)
        
        return {"message": "Chat message saved successfully"}
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/delete-chat-message/{run_id}")
async def delete_chat_message(run_id: str, message_id: str):
    """Delete a chat message by id from history"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")

        chat_history_file = run_path / "chat_history.json"
        if not chat_history_file.exists():
            return {"message": "No history to delete"}

        with open(chat_history_file, 'r', encoding='utf-8') as f:
            chat_history = json.load(f)

        new_history = [m for m in chat_history if str(m.get('id')) != str(message_id)]

        with open(chat_history_file, 'w', encoding='utf-8') as f:
            json.dump(new_history, f, indent=2, ensure_ascii=False)

        return {"message": "Deleted", "deleted_id": message_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/delete-run/{run_id}")
async def delete_run(run_id: str):
    """Delete an entire run folder from analysis_runs."""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")

        # Safety: restrict to folders named run_*
        if not run_id.startswith("run_"):
            raise HTTPException(status_code=400, detail="Invalid run id")

        shutil.rmtree(run_path)
        return {"message": "Run deleted", "run_id": run_id}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/delete-file/{run_id}/{filename}")
async def delete_file(run_id: str, filename: str):
    """Delete a specific file from a run's input directory."""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        file_path = run_path / "input" / filename
        if not file_path.exists():
            raise HTTPException(status_code=404, detail="File not found")
        
        file_path.unlink()
        
        # Get remaining files
        input_dir = run_path / "input"
        remaining_files = [f.name for f in input_dir.glob("*.csv")]
        
        return {
            "message": f"File {filename} deleted successfully",
            "remaining_files": remaining_files
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/get-query-results/{run_id}/{result_file}")
async def get_query_results(run_id: str, result_file: str):
    """Get query results as JSON"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        result_file_path = run_path / "results" / result_file
        if not result_file_path.exists():
            raise HTTPException(status_code=404, detail="Result file not found")
        
        # Read CSV and convert to JSON
        df = pd.read_csv(result_file_path)
        
        return {
            "data": df.to_dict('records'),
            "columns": df.columns.tolist(),
            "row_count": len(df)
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/export-results/{run_id}")
async def export_results(run_id: str, request: Dict[str, Any]):
    """Export query results as CSV"""
    try:
        run_path = runs_dir / run_id
        if not run_path.exists():
            raise HTTPException(status_code=404, detail="Run not found")
        
        data = request.get("data", [])
        if not data:
            raise HTTPException(status_code=400, detail="No data to export")
        
        # Create export directory
        export_dir = run_path / "exports"
        export_dir.mkdir(exist_ok=True)
        
        # Generate filename
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        export_file = export_dir / f"query_results_{timestamp}.csv"
        
        # Convert to DataFrame and save
        df = pd.DataFrame(data)
        df.to_csv(export_file, index=False)
        
        # Return file for download
        return FileResponse(export_file, filename=export_file.name)
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
