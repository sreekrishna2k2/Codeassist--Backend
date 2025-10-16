#!/usr/bin/env python3
"""
Test script to verify backend endpoints are working correctly
"""

import requests
import json
import os
from pathlib import Path

# Test the get-tables endpoint
def test_get_tables():
    base_url = "http://localhost:8000"
    
    # First, let's see what runs exist
    print("Testing get-runs endpoint...")
    try:
        response = requests.get(f"{base_url}/get-runs")
        print(f"Status: {response.status_code}")
        if response.status_code == 200:
            runs = response.json()
            print(f"Found {len(runs)} runs")
            for run in runs:
                print(f"  - {run['run_id']} (created: {run['created_at']})")
                
            # Test get-tables for the first run
            if runs:
                run_id = runs[0]['run_id']
                print(f"\nTesting get-tables for run: {run_id}")
                response = requests.get(f"{base_url}/get-tables/{run_id}")
                print(f"Status: {response.status_code}")
                if response.status_code == 200:
                    tables = response.json()
                    print(f"Found {len(tables)} tables")
                    for table in tables:
                        print(f"  - {table['name']} (hasDescriptions: {table['hasDescriptions']})")
                else:
                    print(f"Error: {response.text}")
        else:
            print(f"Error: {response.text}")
    except Exception as e:
        print(f"Error connecting to backend: {e}")

if __name__ == "__main__":
    test_get_tables()


