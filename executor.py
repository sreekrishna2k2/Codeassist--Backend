#!/usr/bin/env python3
"""
SQL Query Executor

This agent executes SQL queries from the queries folder on the raw tables
in the input folder and saves the results to a new results folder within the run.

Usage:
    python executor.py <run_folder> [query_file.json]
    python executor.py analysis_runs/run_6_data
    python executor.py analysis_runs/run_6_data query_20250916_230557_-6815281.json

Author: AI Assistant
Date: 2025
"""

import pandas as pd
import json
import argparse
import sys
from pathlib import Path
import time
from typing import List, Dict, Any, Optional
import sqlite3
import os
from datetime import datetime

class SQLExecutor:
    def __init__(self):
        """Initialize the SQL Executor"""
        self.connection = None
        self.tables = {}
        
    def load_tables_from_input(self, input_folder: str) -> Dict[str, pd.DataFrame]:
        """Load all CSV files from input folder into DataFrames"""
        input_path = Path(input_folder)
        
        if not input_path.exists():
            print(f"Error: Input folder '{input_folder}' does not exist")
            return {}
        
        csv_files = list(input_path.glob("*.csv"))
        
        if not csv_files:
            print(f"No CSV files found in {input_folder}")
            return {}
        
        print(f"Loading {len(csv_files)} tables from {input_folder}...")
        
        tables = {}
        for csv_file in csv_files:
            try:
                table_name = csv_file.stem
                df = pd.read_csv(csv_file)
                tables[table_name] = df
                print(f"  ✓ Loaded {table_name}: {len(df)} rows, {len(df.columns)} columns")
            except Exception as e:
                print(f"  ✗ Error loading {csv_file.name}: {e}")
        
        return tables
    
    def create_sqlite_database(self, tables: Dict[str, pd.DataFrame], db_path: str):
        """Create SQLite database from DataFrames"""
        try:
            # Remove existing database if it exists
            if os.path.exists(db_path):
                os.remove(db_path)
            
            # Create new database
            self.connection = sqlite3.connect(db_path)
            
            # Load each table into SQLite
            for table_name, df in tables.items():
                df.to_sql(table_name, self.connection, if_exists='replace', index=False)
                print(f"  ✓ Created table '{table_name}' in SQLite database")
            
            print(f"SQLite database created: {db_path}")
            
        except Exception as e:
            print(f"Error creating SQLite database: {e}")
            raise e
    
    def execute_query(self, query: str) -> pd.DataFrame:
        """Execute SQL query and return results as DataFrame"""
        if not self.connection:
            raise Exception("No database connection available")
        
        try:
            result_df = pd.read_sql_query(query, self.connection)
            return result_df
        except Exception as e:
            print(f"Error executing query: {e}")
            raise e
    
    def load_query_from_file(self, query_file: str) -> Dict[str, Any]:
        """Load query from JSON file"""
        try:
            with open(query_file, 'r', encoding='utf-8') as f:
                query_data = json.load(f)
            
            if 'sql_query' not in query_data:
                raise ValueError("No 'sql_query' field found in query file")
            
            return query_data
        except Exception as e:
            print(f"Error loading query file: {e}")
            raise e
    
    def save_results(self, results_df: pd.DataFrame, query_data: Dict[str, Any], output_file: str):
        """Save query results to CSV file only"""
        try:
            output_path = Path(output_file)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            
            # Save CSV only
            results_df.to_csv(output_path, index=False)
            print(f"Results saved to CSV: {output_path}")
            
        except Exception as e:
            print(f"Error saving results: {e}")
            raise e
    
    def update_run_info_with_execution(self, run_path: Path, query_file: str, result_file: str, execution_time: float):
        """Update run info JSON with execution information"""
        try:
            run_info_file = run_path / "run_info.json"
            
            if run_info_file.exists():
                with open(run_info_file, 'r') as f:
                    run_info = json.load(f)
            else:
                run_info = {
                    "run_id": run_path.name,
                    "created_at": time.strftime('%Y-%m-%d %H:%M:%S'),
                    "executions": []
                }
            
            # Add execution info
            if 'executions' not in run_info:
                run_info['executions'] = []
            
            execution_info = {
                'query_file': query_file,
                'result_file': result_file,
                'execution_time': execution_time,
                'timestamp': time.strftime('%Y-%m-%d %H:%M:%S')
            }
            
            run_info['executions'].append(execution_info)
            
            # Save updated run info
            with open(run_info_file, 'w') as f:
                json.dump(run_info, f, indent=2)
            
            print(f"Updated run info with execution: {run_info_file}")
            
        except Exception as e:
            print(f"Error updating run info: {e}")
    
    def list_queries(self, run_folder: str):
        """List available queries in the run folder"""
        run_path = Path(run_folder)
        queries_dir = run_path / "queries"
        
        if not queries_dir.exists():
            print(f"No queries directory found in {run_folder}")
            return
        
        query_files = list(queries_dir.glob("*.json"))
        
        if not query_files:
            print(f"No query files found in {queries_dir}")
            return
        
        print(f"Available queries in {run_folder}:")
        print("-" * 50)
        
        for i, query_file in enumerate(query_files, 1):
            try:
                with open(query_file, 'r', encoding='utf-8') as f:
                    query_data = json.load(f)
                
                user_query = query_data.get('user_query', 'Unknown query')
                timestamp = query_data.get('timestamp', 'Unknown time')
                
                print(f"{i}. {query_file.name}")
                print(f"   Query: {user_query}")
                print(f"   Created: {timestamp}")
                print()
                
            except Exception as e:
                print(f"{i}. {query_file.name} (Error reading: {e})")
                print()
    
    def execute_single_query(self, run_folder: str, query_file: str = None):
        """Execute a single query or all queries in the run folder"""
        run_path = Path(run_folder)
        input_folder = run_path / "input"
        queries_dir = run_path / "queries"
        results_dir = run_path / "results"
        
        # Validate paths
        if not input_folder.exists():
            print(f"Error: Input folder not found: {input_folder}")
            return
        
        if not queries_dir.exists():
            print(f"Error: Queries folder not found: {queries_dir}")
            return
        
        # Load tables
        print("Loading tables from input folder...")
        tables = self.load_tables_from_input(str(input_folder))
        if not tables:
            print("No tables loaded. Exiting.")
            return
        
        # Create SQLite database
        db_path = run_path / "temp_database.db"
        print("Creating SQLite database...")
        self.create_sqlite_database(tables, str(db_path))
        
        try:
            # Determine which queries to execute
            if query_file:
                # Execute specific query
                query_files = [queries_dir / query_file]
            else:
                # Execute all queries
                query_files = list(queries_dir.glob("*.json"))
            
            if not query_files:
                print("No query files found to execute.")
                return
            
            print(f"Executing {len(query_files)} query(ies)...")
            
            # Execute each query
            for i, query_file in enumerate(query_files, 1):
                print(f"\n[{i}/{len(query_files)}] Executing: {query_file.name}")
                
                try:
                    # Load query
                    query_data = self.load_query_from_file(str(query_file))
                    sql_query = query_data['sql_query']
                    
                    # Fix escaped newlines in SQL query
                    sql_query = sql_query.replace('\\n', '\n').replace('\\t', '\t')
                    
                    print(f"SQL Query: {sql_query}")
                    
                    # Execute query
                    start_time = time.time()
                    results_df = self.execute_query(sql_query)
                    execution_time = time.time() - start_time
                    
                    print(f"Query executed successfully in {execution_time:.2f} seconds")
                    print(f"Results: {len(results_df)} rows, {len(results_df.columns)} columns")
                    
                    # Save results with clean naming
                    results_dir.mkdir(exist_ok=True)
                    result_file = results_dir / f"output_query{i}.csv"
                    self.save_results(results_df, query_data, str(result_file))
                    
                    # Update run info
                    self.update_run_info_with_execution(
                        run_path, 
                        str(query_file), 
                        str(result_file), 
                        execution_time
                    )
                    
                    print(f"✓ Successfully executed {query_file.name}")
                    
                except Exception as e:
                    print(f"✗ Error executing {query_file.name}: {e}")
            
            print(f"\nExecution completed!")
            
        finally:
            # Clean up database connection
            if self.connection:
                self.connection.close()
            
            # Remove temporary database
            if db_path.exists():
                os.remove(db_path)
                print("Temporary database cleaned up.")

def main():
    """Main function"""
    parser = argparse.ArgumentParser(description='Execute SQL queries on raw tables')
    parser.add_argument('run_folder', help='Path to run folder containing input tables and queries')
    parser.add_argument('query_file', nargs='?', help='Specific query file to execute (optional)')
    parser.add_argument('--list', action='store_true', help='List available queries')
    
    args = parser.parse_args()
    
    # Validate run folder
    if not Path(args.run_folder).exists():
        print(f"Error: Run folder '{args.run_folder}' does not exist")
        sys.exit(1)
    
    # Initialize executor
    executor = SQLExecutor()
    
    try:
        if args.list:
            # List available queries
            executor.list_queries(args.run_folder)
        else:
            # Execute queries
            executor.execute_single_query(args.run_folder, args.query_file)
    except KeyboardInterrupt:
        print("\nProcess interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
