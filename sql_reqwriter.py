#!/usr/bin/env python3
"""
SQL Requirement Writer Agent

This agent takes an existing SQL query and user's additional instructions
to modify or build upon the query. It uses the context of the previous query,
table schema, and field descriptions to generate an improved query.

Usage:
    python sql_reqwriter.py <run_folder> <query_id> "additional instructions"
    python sql_reqwriter.py analysis_runs/run_11 query1 "add sorting by amount and limit to top 5"

Author: AI Assistant
Date: 2025
"""

import pandas as pd
import openai
import json
import argparse
import sys
from pathlib import Path
import time
from typing import List, Dict, Any, Optional

# Import config
try:
    from config import openai_api_key
except ImportError:
    print("Error: config.py not found. Please ensure openai_api_key is defined in config.py")
    sys.exit(1)

class SQLReqWriterAgent:
    def __init__(self, api_key: str, model: str = "gpt-4"):
        """
        Initialize the SQL Requirement Writer Agent
        
        Args:
            api_key: OpenAI API key
            model: OpenAI model to use
        """
        self.api_key = api_key
        self.model = model
        self.client = openai.OpenAI(api_key=api_key)
        
    def load_query_context(self, run_folder: str, query_id: str) -> Dict[str, Any]:
        """Load the context for the query modification"""
        run_path = Path(run_folder)
        query_file = run_path / "queries" / f"{query_id}.json"
        
        if not query_file.exists():
            raise FileNotFoundError(f"Query file not found: {query_file}")
        
        # Load the original query
        with open(query_file, 'r', encoding='utf-8') as f:
            query_data = json.load(f)
        
        # Load schema descriptions
        descriptions = self.load_descriptions_from_folder(run_folder)
        
        # Build schema context
        schema_context = self.build_schema_context(descriptions)
        
        return {
            "original_query": query_data,
            "schema_context": schema_context,
            "descriptions": descriptions
        }
    
    def load_descriptions_from_folder(self, run_folder: str) -> Dict[str, pd.DataFrame]:
        """Load all description files from a run folder"""
        run_path = Path(run_folder)
        descriptions_dir = run_path / "descriptions"
        
        if not descriptions_dir.exists():
            print(f"Warning: Descriptions directory not found: {descriptions_dir}")
            return {}
        
        description_files = list(descriptions_dir.glob("*_with_descriptions.csv"))
        
        if not description_files:
            print(f"Warning: No description files found in {descriptions_dir}")
            return {}
        
        print(f"Loading {len(description_files)} description files...")
        
        descriptions = {}
        for file in description_files:
            try:
                df = pd.read_csv(file)
                # Extract table name from filename
                table_name = file.stem.replace('_with_descriptions', '').replace('schema_analysis_', '')
                descriptions[table_name] = df
                print(f"  ✓ Loaded {table_name}: {len(df)} fields")
            except Exception as e:
                print(f"  ✗ Error loading {file.name}: {e}")
        
        return descriptions
    
    def build_schema_context(self, descriptions: Dict[str, pd.DataFrame]) -> str:
        """Build a concise schema context from description files"""
        context = "DATABASE SCHEMA:\n\n"
        
        for table_name, df in descriptions.items():
            context += f"TABLE: {table_name}\n"
            context += "-" * (len(table_name) + 7) + "\n"
            
            for _, row in df.iterrows():
                field_name = row['column_name']
                data_type = row['data_type']
                inferred_type = row['inferred_type']
                description = row['description']
                
                # Only include essential info to keep context short
                context += f"  {field_name} ({data_type})"
                
                # Add key statistics only for important fields
                if inferred_type in ['id', 'primary_key'] or 'id' in field_name.lower():
                    context += " [PRIMARY KEY]"
                elif inferred_type in ['foreign_key'] or any(keyword in field_name.lower() for keyword in ['ref', 'key', 'code']):
                    context += " [FOREIGN KEY]"
                elif row['unique_percentage'] > 90:
                    context += " [UNIQUE]"
                
                context += f" - {description}\n"
            
            context += "\n"
        
        return context
    
    def create_modification_prompt(self, context: Dict[str, Any], additional_instructions: str) -> str:
        """Create a prompt for query modification"""
        original_query = context["original_query"]
        schema_context = context["schema_context"]
        
        prompt = f"""You are an expert SQL developer. A user has an existing SQL query and wants to modify it based on additional instructions.

ORIGINAL USER REQUEST: {original_query['user_query']}

ORIGINAL SQL QUERY:
{original_query['sql_query']}

ORIGINAL COMMENTARY: {original_query['commentary']}

{schema_context}

ADDITIONAL INSTRUCTIONS: {additional_instructions}

TASK: Modify the existing SQL query to incorporate the additional instructions while maintaining the original intent and improving the query based on the new requirements.

INSTRUCTIONS:
1. Analyze the original query and understand its purpose
2. Incorporate the additional instructions into the query
3. Use the database schema context to ensure the modified query is correct
4. Maintain proper SQL syntax and best practices
5. Ensure the query is efficient and well-structured
6. If the additional instructions conflict with the original query, prioritize the additional instructions but explain the changes

Please provide your response in the following JSON format:
{{
    "modified_sql_query": "Your modified SQL query here",
    "commentary": "Explanation of the changes made and how the additional instructions were incorporated",
    "changes_made": "Summary of specific changes made to the original query"
}}

RESPONSE:"""
        
        return prompt
    
    def generate_modified_query(self, context: Dict[str, Any], additional_instructions: str, max_retries: int = 3) -> Dict[str, str]:
        """Generate modified SQL query using OpenAI API"""
        prompt = self.create_modification_prompt(context, additional_instructions)
        
        for attempt in range(max_retries):
            try:
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {
                            "role": "system", 
                            "content": "You are an expert SQL developer who modifies existing queries based on additional requirements. Always provide syntactically correct SQL with proper formatting. Respond with valid JSON format as requested."
                        },
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=2000,
                    temperature=0.1
                )
                
                response_text = response.choices[0].message.content.strip()
                
                # Try to parse JSON response
                try:
                    # Clean up the response text first
                    cleaned_text = response_text.strip()
                    if cleaned_text.startswith('```json'):
                        cleaned_text = cleaned_text[7:]
                    if cleaned_text.endswith('```'):
                        cleaned_text = cleaned_text[:-3]
                    cleaned_text = cleaned_text.strip()
                    
                    # Fix common JSON issues
                    cleaned_text = cleaned_text.replace('\\\n', ' ')  # Remove line continuations
                    cleaned_text = cleaned_text.replace('\\', '\\\\')  # Escape backslashes
                    
                    result = json.loads(cleaned_text)
                    if "modified_sql_query" in result and "commentary" in result:
                        return result
                    else:
                        raise ValueError("Missing required fields in JSON response")
                except (json.JSONDecodeError, ValueError) as e:
                    print(f"JSON parsing failed: {e}")
                    print(f"Response text: {response_text[:200]}...")
                    # Fallback: try to extract SQL and commentary from text
                    return self.parse_fallback_response(response_text)
                    
            except Exception as e:
                print(f"API call attempt {attempt + 1} failed: {e}")
                if attempt < max_retries - 1:
                    time.sleep(2 ** attempt)  # Exponential backoff
                else:
                    raise e
    
    def parse_fallback_response(self, response_text: str) -> Dict[str, str]:
        """Fallback parser for non-JSON responses"""
        # Try to extract JSON-like structure first
        if '"modified_sql_query"' in response_text and '"commentary"' in response_text:
            try:
                # Find the JSON part
                start_idx = response_text.find('{')
                end_idx = response_text.rfind('}') + 1
                if start_idx != -1 and end_idx > start_idx:
                    json_part = response_text[start_idx:end_idx]
                    # Clean up the JSON part
                    json_part = json_part.replace('\\\n', ' ')  # Remove line continuations
                    json_part = json_part.replace('\\', '\\\\')  # Escape backslashes
                    result = json.loads(json_part)
                    return result
            except Exception as e:
                print(f"Fallback JSON parsing failed: {e}")
                pass
        
        # Fallback to line-by-line parsing
        lines = response_text.split('\n')
        sql_lines = []
        commentary_lines = []
        in_sql = False
        in_commentary = False
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
                
            # Look for SQL markers
            if any(keyword in line.upper() for keyword in ['SELECT', 'WITH', 'INSERT', 'UPDATE', 'DELETE']):
                in_sql = True
                in_commentary = False
                sql_lines.append(line)
            elif in_sql and (line.startswith('--') or line.startswith('/*') or line.startswith('*/')):
                sql_lines.append(line)
            elif in_sql and not line.startswith('--') and not line.startswith('/*'):
                sql_lines.append(line)
            elif any(keyword in line.lower() for keyword in ['explanation', 'commentary', 'analysis', 'changes', 'modified']):
                in_commentary = True
                in_sql = False
                commentary_lines.append(line)
            elif in_commentary:
                commentary_lines.append(line)
            elif not in_sql and not in_commentary:
                # Default to commentary if no clear markers
                commentary_lines.append(line)
        
        modified_sql_query = '\n'.join(sql_lines) if sql_lines else response_text
        commentary = '\n'.join(commentary_lines) if commentary_lines else "No commentary provided"
        
        return {
            "modified_sql_query": modified_sql_query,
            "commentary": commentary,
            "changes_made": "Query modified based on additional instructions"
        }
    
    def save_modified_query(self, run_folder: str, query_id: str, modified_result: Dict[str, str], additional_instructions: str):
        """Save the modified query as a new query"""
        run_path = Path(run_folder)
        queries_dir = run_path / "queries"
        queries_dir.mkdir(exist_ok=True)
        
        # Get next query number
        existing_queries = list(queries_dir.glob("query*.json"))
        next_query_num = len(existing_queries) + 1
        
        # Create modified query data
        query_data = {
            "timestamp": time.strftime('%Y-%m-%d %H:%M:%S'),
            "user_query": f"Modified query based on: {additional_instructions}",
            "sql_query": modified_result["modified_sql_query"],
            "commentary": modified_result["commentary"],
            "metadata": {
                "generated_by": "SQL Requirement Writer Agent",
                "model": self.model,
                "base_query": query_id,
                "additional_instructions": additional_instructions,
                "changes_made": modified_result.get("changes_made", "Query modified")
            }
        }
        
        # Save modified query file
        query_file = queries_dir / f"query{next_query_num}.json"
        with open(query_file, 'w', encoding='utf-8') as f:
            json.dump(query_data, f, indent=2, ensure_ascii=False)
        
        print(f"Modified query saved as: {query_file}")
        return str(query_file)
    
    def run(self, run_folder: str, query_id: str, additional_instructions: str):
        """Main method to run the SQL requirement writer agent"""
        print(f"SQL Requirement Writer Agent")
        print(f"Run folder: {run_folder}")
        print(f"Query ID: {query_id}")
        print(f"Additional instructions: {additional_instructions}")
        print("-" * 50)
        
        try:
            # Load context
            print("Loading query context...")
            context = self.load_query_context(run_folder, query_id)
            
            # Generate modified query
            print("Generating modified query...")
            start_time = time.time()
            modified_result = self.generate_modified_query(context, additional_instructions)
            end_time = time.time()
            
            print(f"Query modification completed in {end_time - start_time:.2f} seconds")
            print("\n" + "=" * 50)
            print("MODIFIED SQL QUERY:")
            print("=" * 50)
            print(modified_result["modified_sql_query"])
            print("\n" + "=" * 50)
            print("COMMENTARY:")
            print("=" * 50)
            print(modified_result["commentary"])
            print("=" * 50)
            
            # Save modified query
            print("\nSaving modified query...")
            query_file = self.save_modified_query(run_folder, query_id, modified_result, additional_instructions)
            
            return {
                "modified_sql_query": modified_result["modified_sql_query"],
                "commentary": modified_result["commentary"],
                "changes_made": modified_result.get("changes_made", "Query modified"),
                "new_query_file": query_file
            }
            
        except Exception as e:
            print(f"Error: {e}")
            return None

def main():
    """Main function"""
    parser = argparse.ArgumentParser(description='Modify existing SQL queries based on additional instructions')
    parser.add_argument('run_folder', help='Path to run folder containing the original query')
    parser.add_argument('query_id', help='ID of the query to modify (e.g., query1)')
    parser.add_argument('instructions', help='Additional instructions for modifying the query')
    parser.add_argument('--model', default='gpt-4', help='OpenAI model to use (default: gpt-4)')
    
    args = parser.parse_args()
    
    # Validate run folder
    if not Path(args.run_folder).exists():
        print(f"Error: Run folder '{args.run_folder}' does not exist")
        sys.exit(1)
    
    # Initialize and run agent
    agent = SQLReqWriterAgent(
        api_key=openai_api_key,
        model=args.model
    )
    
    try:
        result = agent.run(
            run_folder=args.run_folder,
            query_id=args.query_id,
            additional_instructions=args.instructions
        )
        
        if result:
            print(f"\n✅ Query modification completed successfully!")
            print(f"New query file: {result['new_query_file']}")
        else:
            print("❌ Query modification failed")
            sys.exit(1)
            
    except KeyboardInterrupt:
        print("\nProcess interrupted by user")
        sys.exit(1)
    except Exception as e:
        print(f"Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
