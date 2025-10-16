#!/usr/bin/env python3
"""
Simple test server to verify the get-tables endpoint
"""

from fastapi import FastAPI, HTTPException
from pathlib import Path
import uvicorn

app = FastAPI()

# Global variables
runs_dir = Path("analysis_runs")

@app.get("/test")
async def test():
    return {"message": "Server is running"}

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

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8001)


