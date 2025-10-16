#!/usr/bin/env python3
"""
Schema Analyzer for CSV Files

This script analyzes CSV files and provides comprehensive statistics for each field including:
- Field name
- Unique values count
- Data type
- Min, Max, Average (for applicable data types)
- Distribution analysis

Usage:
    python schema_analyser.py <path_to_csv_file_or_directory>

Author: AI Assistant
Date: 2025
"""

import pandas as pd
import numpy as np
import os
import sys
import re
import shutil
import time
import json
from pathlib import Path
from datetime import datetime
import warnings
warnings.filterwarnings('ignore')

class RunManager:
    """Manages run folders and file organization for schema analysis"""
    
    def __init__(self, base_output_dir="analysis_runs"):
        self.base_output_dir = Path(base_output_dir)
        self.current_run_dir = None
        self.run_id = None
        self.run_counter_file = self.base_output_dir / "run_counter.txt"
        
    def create_run_folder(self, input_path):
        """Create a new run folder with sequential numbering"""
        # Get next run number
        run_number = self._get_next_run_number()
        input_name = Path(input_path).stem
        
        # Create run ID
        self.run_id = f"run_{run_number}_{input_name}"
        self.current_run_dir = self.base_output_dir / self.run_id
        
        # Create the folder
        self.current_run_dir.mkdir(parents=True, exist_ok=True)
    
    def create_new_run(self, run_name: str = None) -> str:
        """Create a new run directory and return the run ID"""
        # Get next run number
        run_number = self._get_next_run_number()
        
        if run_name:
            self.run_id = f"run_{run_number}_{run_name}"
        else:
            self.run_id = f"run_{run_number}"
        
        # Create run directory
        self.current_run_dir = self.base_output_dir / self.run_id
        self.current_run_dir.mkdir(parents=True, exist_ok=True)
        
        # Create subdirectories
        (self.current_run_dir / "input").mkdir(exist_ok=True)
        (self.current_run_dir / "output").mkdir(exist_ok=True)
        (self.current_run_dir / "logs").mkdir(exist_ok=True)
        
        # Initialize run info
        run_info = {
            "run_id": self.run_id,
            "created_at": time.strftime('%Y-%m-%d %H:%M:%S'),
            "status": "created"
        }
        
        # Save initial run info
        run_info_file = self.current_run_dir / "run_info.json"
        with open(run_info_file, 'w') as f:
            json.dump(run_info, f, indent=2)
        
        return self.run_id
    
    def _get_next_run_number(self):
        """Get the next sequential run number"""
        # Ensure base directory exists
        self.base_output_dir.mkdir(parents=True, exist_ok=True)
        
        # Read current counter or start from 0
        if self.run_counter_file.exists():
            try:
                with open(self.run_counter_file, 'r') as f:
                    current_number = int(f.read().strip())
            except (ValueError, FileNotFoundError):
                current_number = 0
        else:
            current_number = 0
        
        # Increment counter
        next_number = current_number + 1
        
        # Save new counter
        with open(self.run_counter_file, 'w') as f:
            f.write(str(next_number))
        
        return next_number
    
    def copy_input_files(self, input_path):
        """Copy input files to the run folder"""
        if not self.current_run_dir:
            raise ValueError("No run folder created. Call create_run_folder() first.")
        
        input_path = Path(input_path)
        input_folder = self.current_run_dir / "input"
        
        if input_path.is_file():
            # Single file
            shutil.copy2(input_path, input_folder / input_path.name)
            print(f"Copied input file: {input_path.name}")
        elif input_path.is_dir():
            # Directory - copy all CSV files
            csv_files = list(input_path.glob("*.csv"))
            for csv_file in csv_files:
                shutil.copy2(csv_file, input_folder / csv_file.name)
                print(f"Copied input file: {csv_file.name}")
        
        return input_folder
    
    def save_output_file(self, output_file, new_name=None):
        """Save output file to the run folder"""
        if not self.current_run_dir:
            raise ValueError("No run folder created. Call create_run_folder() first.")
        
        output_folder = self.current_run_dir / "output"
        output_path = Path(output_file)
        
        if new_name:
            destination = output_folder / new_name
        else:
            destination = output_folder / output_path.name
        
        shutil.copy2(output_file, destination)
        print(f"Saved output file: {destination.name}")
        return destination
    
    def save_run_info(self, input_path, files_processed, analysis_summary):
        """Save run information and summary"""
        if not self.current_run_dir:
            raise ValueError("No run folder created. Call create_run_folder() first.")
        
        run_info = {
            "run_id": self.run_id,
            "timestamp": datetime.now().isoformat(),
            "input_path": str(input_path),
            "files_processed": files_processed,
            "analysis_summary": analysis_summary,
            "output_files": [str(f) for f in (self.current_run_dir / "output").glob("*")]
        }
        
        import json
        info_file = self.current_run_dir / "run_info.json"
        with open(info_file, 'w', encoding='utf-8') as f:
            json.dump(run_info, f, indent=2, ensure_ascii=False)
        
        print(f"Saved run info: {info_file}")
        return info_file
    
    def get_run_summary(self):
        """Get summary of the current run"""
        if not self.current_run_dir:
            return None
        
        return {
            "run_id": self.run_id,
            "run_folder": str(self.current_run_dir),
            "input_files": [str(f) for f in (self.current_run_dir / "input").glob("*")],
            "output_files": [str(f) for f in (self.current_run_dir / "output").glob("*")]
        }

class SchemaAnalyzer:
    def __init__(self, use_run_manager=True, base_output_dir="analysis_runs"):
        self.results = {}
        self.use_run_manager = use_run_manager
        self.run_manager = RunManager(base_output_dir) if use_run_manager else None
        self.files_processed = []
        
    def analyze_file(self, file_path):
        """Analyze a single CSV file and return detailed statistics"""
        try:
            print(f"\n{'='*80}")
            print(f"ANALYZING FILE: {file_path}")
            print(f"{'='*80}")
            
            # Read CSV file
            df = pd.read_csv(file_path)
            
            print(f"File loaded successfully!")
            print(f"Shape: {df.shape[0]} rows × {df.shape[1]} columns")
            print(f"Memory usage: {df.memory_usage(deep=True).sum() / 1024**2:.2f} MB")
            
            # Create analysis results
            analysis_results = {
                'file_name': os.path.basename(file_path),
                'file_path': file_path,
                'total_rows': len(df),
                'total_columns': len(df.columns),
                'columns': {}
            }
            
            # Analyze each column
            for col in df.columns:
                print(f"\n--- Analyzing Column: {col} ---")
                col_analysis = self._analyze_column(df, col)
                analysis_results['columns'][col] = col_analysis
                
                # Print summary for this column
                self._print_column_summary(col, col_analysis)
            
            self.results[file_path] = analysis_results
            self.files_processed.append(file_path)
            return analysis_results
            
        except Exception as e:
            print(f"Error analyzing file {file_path}: {str(e)}")
            return None
    
    def _analyze_column(self, df, column_name):
        """Analyze a single column and return comprehensive statistics"""
        col = df[column_name]
        
        # Basic info
        total_count = len(col)
        non_null_count = col.count()
        null_count = total_count - non_null_count
        null_percentage = (null_count / total_count) * 100
        
        # Unique values
        unique_count = col.nunique()
        unique_percentage = (unique_count / non_null_count) * 100 if non_null_count > 0 else 0
        
        # Data type analysis
        dtype = str(col.dtype)
        inferred_type = self._infer_data_type(col)
        
        # Get unique values (limited to first 20 for display)
        unique_values = col.dropna().unique()
        unique_values_display = unique_values[:20].tolist()
        if len(unique_values) > 20:
            unique_values_display.append(f"... and {len(unique_values) - 20} more")
        
        # Initialize result dictionary
        result = {
            'field_name': column_name,
            'data_type': dtype,
            'inferred_type': inferred_type,
            'total_count': total_count,
            'non_null_count': non_null_count,
            'null_count': null_count,
            'null_percentage': round(null_percentage, 2),
            'unique_count': unique_count,
            'unique_percentage': round(unique_percentage, 2),
            'unique_values': unique_values_display,
            'min_value': None,
            'max_value': None,
            'mean_value': None,
            'median_value': None,
            'std_value': None,
            'distribution': {}
        }
        
        # Numeric analysis
        if inferred_type in ['numeric', 'integer', 'float']:
            try:
                numeric_col = pd.to_numeric(col, errors='coerce')
                if not numeric_col.isna().all():
                    result['min_value'] = float(numeric_col.min()) if not pd.isna(numeric_col.min()) else None
                    result['max_value'] = float(numeric_col.max()) if not pd.isna(numeric_col.max()) else None
                    result['mean_value'] = float(numeric_col.mean()) if not pd.isna(numeric_col.mean()) else None
                    result['median_value'] = float(numeric_col.median()) if not pd.isna(numeric_col.median()) else None
                    result['std_value'] = float(numeric_col.std()) if not pd.isna(numeric_col.std()) else None
            except Exception as e:
                print(f"Warning: Could not analyze numeric column {column_name}: {str(e)}")
                # Try to convert to string and analyze as categorical
                result['inferred_type'] = 'string'
        
        # Date analysis
        elif inferred_type == 'datetime':
            date_col = pd.to_datetime(col, errors='coerce')
            if not date_col.isna().all():
                result['min_value'] = str(date_col.min()) if not pd.isna(date_col.min()) else None
                result['max_value'] = str(date_col.max()) if not pd.isna(date_col.max()) else None
        
        # Distribution analysis
        try:
            result['distribution'] = self._analyze_distribution(col, inferred_type)
        except Exception as e:
            print(f"Warning: Could not analyze distribution for column {column_name}: {str(e)}")
            result['distribution'] = {}
        
        # Histogram analysis for applicable data types
        result['histogram'] = self._generate_histogram(col, inferred_type)
        
        return result
    
    def _infer_data_type(self, series):
        """Infer the actual data type of a pandas Series"""
        # Remove null values for analysis
        clean_series = series.dropna()
        
        if len(clean_series) == 0:
            return 'empty'
        
        # Check if it's numeric
        if pd.api.types.is_numeric_dtype(series):
            if pd.api.types.is_integer_dtype(series):
                return 'integer'
            else:
                return 'float'
        
        # Check if it's datetime
        if pd.api.types.is_datetime64_any_dtype(series):
            return 'datetime'
        
        # Try to convert to datetime
        try:
            pd.to_datetime(clean_series, errors='raise')
            return 'datetime'
        except:
            pass
        
        # Try to convert to numeric
        try:
            pd.to_numeric(clean_series, errors='raise')
            return 'numeric'
        except:
            pass
        
        # Check if it's boolean
        if pd.api.types.is_bool_dtype(series):
            return 'boolean'
        
        # Check for string boolean values
        if series.dtype == 'object':
            unique_vals = clean_series.unique()
            if len(unique_vals) <= 2 and all(str(val).lower() in ['true', 'false', 't', 'f', '1', '0', 'yes', 'no', 'y', 'n'] for val in unique_vals):
                return 'boolean'
        
        # Check if it's categorical
        if series.dtype == 'category':
            return 'categorical'
        
        # Check string patterns
        sample_values = clean_series.head(100).astype(str)
        
        # Check for ID patterns
        if all(re.match(r'^[A-Z]{3}\d+$', str(val)) for val in sample_values):
            return 'id'
        
        # Check for email patterns
        if all('@' in str(val) and '.' in str(val) for val in sample_values):
            return 'email'
        
        # Check for phone patterns
        if all(re.match(r'^\d{10}$', str(val).replace('-', '').replace(' ', '')) for val in sample_values):
            return 'phone'
        
        # Default to string
        return 'string'
    
    def _analyze_distribution(self, series, data_type):
        """Analyze the distribution of values in a series"""
        distribution = {}
        
        if data_type in ['string', 'categorical', 'id', 'email', 'phone']:
            # Value counts for categorical data
            value_counts = series.value_counts()
            distribution['top_values'] = value_counts.head(10).to_dict()
            distribution['value_counts'] = len(value_counts)
            
        elif data_type in ['numeric', 'integer', 'float']:
            # Numeric distribution
            numeric_series = pd.to_numeric(series, errors='coerce')
            if not numeric_series.isna().all():
                distribution['quartiles'] = {
                    'q1': float(numeric_series.quantile(0.25)),
                    'q2': float(numeric_series.quantile(0.5)),
                    'q3': float(numeric_series.quantile(0.75))
                }
                distribution['range'] = float(numeric_series.max() - numeric_series.min())
                distribution['variance'] = float(numeric_series.var())
                distribution['skewness'] = float(numeric_series.skew())
                distribution['kurtosis'] = float(numeric_series.kurtosis())
        
        elif data_type == 'datetime':
            # Date distribution
            date_series = pd.to_datetime(series, errors='coerce')
            if not date_series.isna().all():
                distribution['date_range_days'] = (date_series.max() - date_series.min()).days
                distribution['year_range'] = [int(date_series.min().year), int(date_series.max().year)]
                distribution['month_distribution'] = date_series.dt.month.value_counts().to_dict()
                distribution['day_of_week_distribution'] = date_series.dt.day_name().value_counts().to_dict()
        
        elif data_type == 'boolean':
            # Boolean distribution
            bool_counts = series.value_counts()
            distribution['true_count'] = int(bool_counts.get(True, 0))
            distribution['false_count'] = int(bool_counts.get(False, 0))
            distribution['true_percentage'] = float((bool_counts.get(True, 0) / len(series)) * 100)
        
        return distribution
    
    def _generate_histogram(self, series, data_type):
        """Generate histogram data for applicable data types"""
        histogram = {
            'applicable': False,
            'bins': [],
            'counts': [],
            'bin_edges': [],
            'bin_centers': [],
            'total_values': 0
        }
        
        if data_type in ['numeric', 'integer', 'float']:
            # Generate histogram for numeric data
            try:
                numeric_series = pd.to_numeric(series, errors='coerce').dropna()
                if len(numeric_series) > 0:
                    histogram['applicable'] = True
                    histogram['total_values'] = len(numeric_series)
                    
                    # Calculate optimal number of bins using Sturges' rule
                    n_bins = min(20, max(10, int(np.ceil(np.log2(len(numeric_series)) + 1))))
                    
                    # Generate histogram
                    counts, bin_edges = np.histogram(numeric_series, bins=n_bins)
                    bin_centers = (bin_edges[:-1] + bin_edges[1:]) / 2
                    
                    histogram['bins'] = [f"{bin_edges[i]:.2f}-{bin_edges[i+1]:.2f}" for i in range(len(bin_edges)-1)]
                    histogram['counts'] = counts.tolist()
                    histogram['bin_edges'] = bin_edges.tolist()
                    histogram['bin_centers'] = bin_centers.tolist()
            except Exception as e:
                print(f"Warning: Could not generate histogram for numeric column: {str(e)}")
                histogram['applicable'] = False
                
        elif data_type == 'datetime':
            # Generate histogram for datetime data (by year, month, day)
            date_series = pd.to_datetime(series, errors='coerce').dropna()
            if len(date_series) > 0:
                histogram['applicable'] = True
                histogram['total_values'] = len(date_series)
                
                # Year histogram
                year_counts = date_series.dt.year.value_counts().sort_index()
                histogram['year_histogram'] = {
                    'bins': year_counts.index.tolist(),
                    'counts': year_counts.values.tolist()
                }
                
                # Month histogram
                month_counts = date_series.dt.month.value_counts().sort_index()
                histogram['month_histogram'] = {
                    'bins': month_counts.index.tolist(),
                    'counts': month_counts.values.tolist()
                }
                
                # Day of week histogram
                dow_counts = date_series.dt.day_name().value_counts()
                histogram['day_of_week_histogram'] = {
                    'bins': dow_counts.index.tolist(),
                    'counts': dow_counts.values.tolist()
                }
                
        elif data_type in ['string', 'categorical', 'id', 'email', 'phone']:
            # Generate histogram for categorical data (value counts)
            value_counts = series.value_counts()
            if len(value_counts) > 0:
                histogram['applicable'] = True
                histogram['total_values'] = len(series)
                
                # Take top 20 values for histogram
                top_values = value_counts.head(20)
                histogram['categorical_histogram'] = {
                    'bins': top_values.index.tolist(),
                    'counts': top_values.values.tolist()
                }
                
        elif data_type == 'boolean':
            # Generate histogram for boolean data
            bool_counts = series.value_counts()
            if len(bool_counts) > 0:
                histogram['applicable'] = True
                histogram['total_values'] = len(series)
                
                histogram['boolean_histogram'] = {
                    'bins': ['False', 'True'],
                    'counts': [
                        int(bool_counts.get(False, 0)),
                        int(bool_counts.get(True, 0))
                    ]
                }
        
        return histogram
    
    def _print_column_summary(self, column_name, analysis):
        """Print a summary of column analysis"""
        print(f"Field: {analysis['field_name']}")
        print(f"Data Type: {analysis['data_type']} ({analysis['inferred_type']})")
        print(f"Total Values: {analysis['total_count']:,}")
        print(f"Non-Null Values: {analysis['non_null_count']:,} ({100 - analysis['null_percentage']:.1f}%)")
        print(f"Null Values: {analysis['null_count']:,} ({analysis['null_percentage']:.1f}%)")
        print(f"Unique Values: {analysis['unique_count']:,} ({analysis['unique_percentage']:.1f}%)")
        
        if analysis['min_value'] is not None:
            print(f"Min: {analysis['min_value']}")
        if analysis['max_value'] is not None:
            print(f"Max: {analysis['max_value']}")
        if analysis['mean_value'] is not None:
            print(f"Mean: {analysis['mean_value']:.2f}")
        if analysis['median_value'] is not None:
            print(f"Median: {analysis['median_value']:.2f}")
        if analysis['std_value'] is not None:
            print(f"Std Dev: {analysis['std_value']:.2f}")
        
        # Show sample unique values
        if len(analysis['unique_values']) > 0:
            print(f"Sample Values: {analysis['unique_values'][:5]}")
            if len(analysis['unique_values']) > 5:
                print(f"              ... and {len(analysis['unique_values']) - 5} more")
        
        # Show histogram info
        if analysis['histogram']['applicable']:
            print(f"Histogram: Available ({analysis['histogram']['total_values']} values)")
            if 'bins' in analysis['histogram'] and len(analysis['histogram']['bins']) > 0:
                print(f"Bins: {len(analysis['histogram']['bins'])} bins")
        else:
            print("Histogram: Not applicable for this data type")
    
    def analyze_directory(self, directory_path):
        """Analyze all CSV files in a directory"""
        directory_path = Path(directory_path)
        csv_files = list(directory_path.glob("*.csv"))
        
        if not csv_files:
            print(f"No CSV files found in directory: {directory_path}")
            return
        
        print(f"Found {len(csv_files)} CSV files in directory: {directory_path}")
        
        successful_files = 0
        failed_files = []
        
        for csv_file in csv_files:
            print(f"\nProcessing: {csv_file.name}")
            result = self.analyze_file(str(csv_file))
            if result is not None:
                successful_files += 1
            else:
                failed_files.append(csv_file.name)
        
        print(f"\nDirectory analysis complete:")
        print(f"Successfully processed: {successful_files} files")
        if failed_files:
            print(f"Failed to process: {len(failed_files)} files - {', '.join(failed_files)}")
    
    def generate_summary_report(self):
        """Generate a summary report of all analyzed files"""
        if not self.results:
            print("No files have been analyzed yet.")
            return
        
        print(f"\n{'='*80}")
        print("SUMMARY REPORT")
        print(f"{'='*80}")
        
        for file_path, analysis in self.results.items():
            print(f"\nFile: {analysis['file_name']}")
            print(f"Rows: {analysis['total_rows']:,}, Columns: {analysis['total_columns']}")
            
            # Summary by data type
            type_counts = {}
            for col_name, col_analysis in analysis['columns'].items():
                inferred_type = col_analysis['inferred_type']
                type_counts[inferred_type] = type_counts.get(inferred_type, 0) + 1
            
            print("Data Type Distribution:")
            for data_type, count in sorted(type_counts.items()):
                print(f"  {data_type}: {count} columns")
    
    def export_to_csv(self, output_file="schema_analysis_report.csv"):
        """Export analysis results to CSV"""
        if not self.results:
            print("No files have been analyzed yet.")
            return
        
        # Prepare data for export
        export_data = []
        
        for file_path, analysis in self.results.items():
            for col_name, col_analysis in analysis['columns'].items():
                row = {
                    'file_name': analysis['file_name'],
                    'field_name': col_analysis['field_name'],
                    'data_type': col_analysis['data_type'],
                    'inferred_type': col_analysis['inferred_type'],
                    'total_count': col_analysis['total_count'],
                    'non_null_count': col_analysis['non_null_count'],
                    'null_count': col_analysis['null_count'],
                    'null_percentage': col_analysis['null_percentage'],
                    'unique_count': col_analysis['unique_count'],
                    'unique_percentage': col_analysis['unique_percentage'],
                    'min_value': col_analysis['min_value'],
                    'max_value': col_analysis['max_value'],
                    'mean_value': col_analysis['mean_value'],
                    'median_value': col_analysis['median_value'],
                    'std_value': col_analysis['std_value'],
                    'histogram_applicable': col_analysis['histogram']['applicable']
                }
                export_data.append(row)
        
        # Create DataFrame and export
        df_export = pd.DataFrame(export_data)
        df_export.to_csv(output_file, index=False)
        print(f"Analysis results exported to: {output_file}")
    
    def export_to_json(self, output_file="schema_analysis_report.json"):
        """Export complete analysis results to JSON including histograms"""
        if not self.results:
            print("No files have been analyzed yet.")
            return
        
        import json
        
        # Convert numpy types to Python native types for JSON serialization
        def convert_numpy_types(obj):
            if isinstance(obj, np.integer):
                return int(obj)
            elif isinstance(obj, np.floating):
                return float(obj)
            elif isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, dict):
                return {key: convert_numpy_types(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_numpy_types(item) for item in obj]
            else:
                return obj
        
        # Convert results to JSON-serializable format
        json_results = convert_numpy_types(self.results)
        
        # Write to JSON file
        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(json_results, f, indent=2, ensure_ascii=False)
        
        print(f"Complete analysis results with histograms exported to: {output_file}")
    
    def export_for_llm(self, output_file="schema_analysis_complete.csv"):
        """Export analysis results in a human-readable format optimized for LLM processing"""
        if not self.results:
            print("No files have been analyzed yet.")
            return
        
        exported_files = []
        
        # Export each file separately
        for file_path, analysis in self.results.items():
            file_name = analysis['file_name']
            base_name = Path(file_name).stem
            
            # Prepare data for this specific file
            llm_data = []
            
            for col_name, col_analysis in analysis['columns'].items():
                # Convert complex data to clean formats
                unique_values_text = self._format_unique_values_clean(col_analysis['unique_values'])
                histogram_json = self._format_histogram_json(col_analysis['histogram'])
                
                row = {
                    'file_name': analysis['file_name'],
                    'column_name': col_analysis['field_name'],
                    'data_type': col_analysis['data_type'],
                    'inferred_type': col_analysis['inferred_type'],
                    'total_count': col_analysis['total_count'],
                    'non_null_count': col_analysis['non_null_count'],
                    'null_count': col_analysis['null_count'],
                    'null_percentage': col_analysis['null_percentage'],
                    'unique_count': col_analysis['unique_count'],
                    'unique_percentage': col_analysis['unique_percentage'],
                    'min_value': col_analysis['min_value'],
                    'max_value': col_analysis['max_value'],
                    'mean_value': col_analysis['mean_value'],
                    'median_value': col_analysis['median_value'],
                    'std_value': col_analysis['std_value'],
                    'unique_values': unique_values_text,
                    'histogram': histogram_json,
                    'has_histogram': col_analysis['histogram']['applicable']
                }
                llm_data.append(row)
            
            # Create DataFrame and export for this file
            df_llm = pd.DataFrame(llm_data)
            
            if self.run_manager:
                # Write directly to run directory
                individual_file = self.run_manager.current_run_dir / "output" / f"schema_analysis_{base_name}.csv"
                df_llm.to_csv(individual_file, index=False)
                print(f"Schema analysis for {file_name} exported to: {individual_file}")
                exported_files.append(str(individual_file))
            else:
                # Fallback to current directory if no run manager
                individual_file = f"schema_analysis_{base_name}.csv"
                df_llm.to_csv(individual_file, index=False)
                print(f"Schema analysis for {file_name} exported to: {individual_file}")
                exported_files.append(individual_file)
        
        
        return exported_files
    
    def _format_unique_values_clean(self, unique_values):
        """Format unique values as clean text without commentary"""
        if not unique_values:
            return ""
        
        # Show first 10 values, then indicate if there are more
        if len(unique_values) <= 10:
            return ", ".join([str(v) for v in unique_values])
        else:
            sample = ", ".join([str(v) for v in unique_values[:10]])
            return f"{sample} ... and {len(unique_values) - 10} more values"
    
    def _format_histogram_json(self, histogram_data):
        """Format histogram data as clean nested JSON for frontend"""
        if not histogram_data.get('applicable', False):
            return ""
        
        import json
        
        # Convert numpy types to Python native types
        def convert_numpy_types(obj):
            if isinstance(obj, np.integer):
                return int(obj)
            elif isinstance(obj, np.floating):
                return float(obj)
            elif isinstance(obj, np.ndarray):
                return obj.tolist()
            elif isinstance(obj, dict):
                return {key: convert_numpy_types(value) for key, value in obj.items()}
            elif isinstance(obj, list):
                return [convert_numpy_types(item) for item in obj]
            else:
                return obj
        
        # Create clean histogram structure
        histogram_json = {
            "applicable": True,
            "total_values": histogram_data.get('total_values', 0)
        }
        
        if 'bins' in histogram_data and histogram_data['bins']:
            # Numeric histogram
            histogram_json["type"] = "numeric"
            histogram_json["bins"] = histogram_data['bins']
            histogram_json["counts"] = histogram_data['counts']
            histogram_json["bin_edges"] = histogram_data.get('bin_edges', [])
            histogram_json["bin_centers"] = histogram_data.get('bin_centers', [])
        
        elif 'categorical_histogram' in histogram_data:
            # Categorical histogram
            cat_hist = histogram_data['categorical_histogram']
            histogram_json["type"] = "categorical"
            histogram_json["values"] = cat_hist['bins']
            histogram_json["counts"] = cat_hist['counts']
        
        elif 'year_histogram' in histogram_data:
            # Date histogram - years
            year_hist = histogram_data['year_histogram']
            histogram_json["type"] = "date_years"
            histogram_json["years"] = year_hist['bins']
            histogram_json["counts"] = year_hist['counts']
        
        elif 'month_histogram' in histogram_data:
            # Date histogram - months
            month_hist = histogram_data['month_histogram']
            month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 
                          'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            histogram_json["type"] = "date_months"
            histogram_json["months"] = [month_names[month-1] if 1 <= month <= 12 else f"Month {month}" 
                                      for month in month_hist['bins']]
            histogram_json["counts"] = month_hist['counts']
        
        elif 'day_of_week_histogram' in histogram_data:
            # Date histogram - days of week
            dow_hist = histogram_data['day_of_week_histogram']
            histogram_json["type"] = "date_days"
            histogram_json["days"] = dow_hist['bins']
            histogram_json["counts"] = dow_hist['counts']
        
        elif 'boolean_histogram' in histogram_data:
            # Boolean histogram
            bool_hist = histogram_data['boolean_histogram']
            histogram_json["type"] = "boolean"
            histogram_json["values"] = bool_hist['bins']
            histogram_json["counts"] = bool_hist['counts']
        
        else:
            histogram_json["type"] = "unknown"
        
        # Convert to JSON string
        return json.dumps(convert_numpy_types(histogram_json), ensure_ascii=False)
    
    def _format_histogram(self, histogram_data):
        """Format histogram data as human-readable text"""
        if not histogram_data.get('applicable', False):
            return "Histogram not applicable for this data type"
        
        text_parts = []
        
        if 'bins' in histogram_data and histogram_data['bins']:
            # Numeric histogram
            text_parts.append(f"Distribution across {len(histogram_data['bins'])} bins:")
            for i, (bin_range, count) in enumerate(zip(histogram_data['bins'], histogram_data['counts'])):
                if i < 5:  # Show first 5 bins
                    text_parts.append(f"  {bin_range}: {count} values")
                elif i == 5:
                    text_parts.append(f"  ... and {len(histogram_data['bins']) - 5} more bins")
                    break
        
        elif 'categorical_histogram' in histogram_data:
            # Categorical histogram
            cat_hist = histogram_data['categorical_histogram']
            text_parts.append(f"Value distribution (top {len(cat_hist['bins'])} values):")
            for value, count in zip(cat_hist['bins'], cat_hist['counts']):
                text_parts.append(f"  '{value}': {count} occurrences")
        
        elif 'year_histogram' in histogram_data:
            # Date histogram
            year_hist = histogram_data['year_histogram']
            text_parts.append(f"Year distribution:")
            for year, count in zip(year_hist['bins'], year_hist['counts']):
                text_parts.append(f"  {year}: {count} records")
        
        elif 'month_histogram' in histogram_data:
            # Month histogram
            month_hist = histogram_data['month_histogram']
            month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 
                          'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            text_parts.append(f"Month distribution:")
            for month, count in zip(month_hist['bins'], month_hist['counts']):
                month_name = month_names[month-1] if 1 <= month <= 12 else f"Month {month}"
                text_parts.append(f"  {month_name}: {count} records")
        
        elif 'boolean_histogram' in histogram_data:
            # Boolean histogram
            bool_hist = histogram_data['boolean_histogram']
            text_parts.append("Boolean distribution:")
            for value, count in zip(bool_hist['bins'], bool_hist['counts']):
                text_parts.append(f"  {value}: {count} occurrences")
        
        return "\n".join(text_parts) if text_parts else "No histogram data available"
    
    def _format_histogram_complete(self, histogram_data):
        """Format histogram data with ALL details - no exclusions"""
        if not histogram_data.get('applicable', False):
            return "Histogram not applicable for this data type"
        
        text_parts = []
        
        if 'bins' in histogram_data and histogram_data['bins']:
            # Numeric histogram - show ALL bins
            text_parts.append(f"Distribution across {len(histogram_data['bins'])} bins:")
            for bin_range, count in zip(histogram_data['bins'], histogram_data['counts']):
                text_parts.append(f"  {bin_range}: {count} values")
        
        elif 'categorical_histogram' in histogram_data:
            # Categorical histogram - show ALL values
            cat_hist = histogram_data['categorical_histogram']
            text_parts.append(f"Value distribution (all {len(cat_hist['bins'])} values):")
            for value, count in zip(cat_hist['bins'], cat_hist['counts']):
                text_parts.append(f"  '{value}': {count} occurrences")
        
        elif 'year_histogram' in histogram_data:
            # Date histogram - show ALL years
            year_hist = histogram_data['year_histogram']
            text_parts.append(f"Year distribution (all {len(year_hist['bins'])} years):")
            for year, count in zip(year_hist['bins'], year_hist['counts']):
                text_parts.append(f"  {year}: {count} records")
        
        elif 'month_histogram' in histogram_data:
            # Month histogram - show ALL months
            month_hist = histogram_data['month_histogram']
            month_names = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 
                          'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
            text_parts.append(f"Month distribution (all {len(month_hist['bins'])} months):")
            for month, count in zip(month_hist['bins'], month_hist['counts']):
                month_name = month_names[month-1] if 1 <= month <= 12 else f"Month {month}"
                text_parts.append(f"  {month_name}: {count} records")
        
        elif 'day_of_week_histogram' in histogram_data:
            # Day of week histogram - show ALL days
            dow_hist = histogram_data['day_of_week_histogram']
            text_parts.append(f"Day of week distribution (all {len(dow_hist['bins'])} days):")
            for day, count in zip(dow_hist['bins'], dow_hist['counts']):
                text_parts.append(f"  {day}: {count} records")
        
        elif 'boolean_histogram' in histogram_data:
            # Boolean histogram - show both values
            bool_hist = histogram_data['boolean_histogram']
            text_parts.append("Boolean distribution:")
            for value, count in zip(bool_hist['bins'], bool_hist['counts']):
                text_parts.append(f"  {value}: {count} occurrences")
        
        # Add additional histogram metadata if available
        if 'total_values' in histogram_data:
            text_parts.append(f"Total values analyzed: {histogram_data['total_values']}")
        
        if 'bin_edges' in histogram_data and histogram_data['bin_edges']:
            text_parts.append(f"Bin edges: {histogram_data['bin_edges']}")
        
        if 'bin_centers' in histogram_data and histogram_data['bin_centers']:
            text_parts.append(f"Bin centers: {histogram_data['bin_centers']}")
        
        return "\n".join(text_parts) if text_parts else "No histogram data available"
    
    def _format_distribution(self, distribution_data):
        """Format distribution data as human-readable text"""
        if not distribution_data:
            return "No distribution data available"
        
        text_parts = []
        
        # Numeric distribution
        if 'quartiles' in distribution_data:
            q = distribution_data['quartiles']
            text_parts.append(f"Quartiles: Q1={q['q1']:.2f}, Q2={q['q2']:.2f}, Q3={q['q3']:.2f}")
        
        if 'range' in distribution_data:
            text_parts.append(f"Range: {distribution_data['range']:.2f}")
        
        if 'variance' in distribution_data:
            text_parts.append(f"Variance: {distribution_data['variance']:.2f}")
        
        if 'skewness' in distribution_data:
            skew = distribution_data['skewness']
            skew_desc = "right-skewed" if skew > 0.5 else "left-skewed" if skew < -0.5 else "approximately normal"
            text_parts.append(f"Skewness: {skew:.2f} ({skew_desc})")
        
        if 'kurtosis' in distribution_data:
            kurt = distribution_data['kurtosis']
            kurt_desc = "heavy-tailed" if kurt > 3 else "light-tailed" if kurt < 3 else "normal-tailed"
            text_parts.append(f"Kurtosis: {kurt:.2f} ({kurt_desc})")
        
        # Categorical distribution
        if 'top_values' in distribution_data:
            top_vals = distribution_data['top_values']
            text_parts.append(f"Most common values:")
            for value, count in list(top_vals.items())[:5]:
                text_parts.append(f"  '{value}': {count} occurrences")
        
        # Date distribution
        if 'date_range_days' in distribution_data:
            days = distribution_data['date_range_days']
            years = days / 365.25
            text_parts.append(f"Date range: {days} days ({years:.1f} years)")
        
        if 'year_range' in distribution_data:
            year_range = distribution_data['year_range']
            text_parts.append(f"Year range: {year_range[0]} to {year_range[1]}")
        
        # Boolean distribution
        if 'true_count' in distribution_data:
            true_count = distribution_data['true_count']
            false_count = distribution_data['false_count']
            true_pct = distribution_data['true_percentage']
            text_parts.append(f"Boolean distribution: True={true_count} ({true_pct:.1f}%), False={false_count}")
        
        return "\n".join(text_parts) if text_parts else "No distribution data available"

def main():
    """Main function to run the schema analyzer"""
    if len(sys.argv) != 2:
        print("Usage: python schema_analyser.py <path_to_csv_file_or_directory>")
        print("Example: python schema_analyser.py data/")
        print("Example: python schema_analyser.py data/customer_info.csv")
        sys.exit(1)
    
    path = sys.argv[1]
    
    if not os.path.exists(path):
        print(f"Error: Path '{path}' does not exist.")
        sys.exit(1)
    
    # Initialize analyzer with run manager
    analyzer = SchemaAnalyzer(use_run_manager=True)
    
    # Create run folder and copy input files
    if analyzer.run_manager:
        analyzer.run_manager.create_run_folder(path)
        analyzer.run_manager.copy_input_files(path)
    
    if os.path.isfile(path):
        # Analyze single file
        if path.lower().endswith('.csv'):
            analyzer.analyze_file(path)
        else:
            print("Error: File must be a CSV file.")
            sys.exit(1)
    elif os.path.isdir(path):
        # Analyze directory
        analyzer.analyze_directory(path)
    else:
        print(f"Error: '{path}' is neither a file nor a directory.")
        sys.exit(1)
    
    # Generate summary report
    analyzer.generate_summary_report()
    
    # Export results - only the comprehensive LLM-friendly file
    analyzer.export_for_llm()
    
    # Save run information
    if analyzer.run_manager:
        analysis_summary = {
            "total_files_processed": len(analyzer.files_processed),
            "total_columns_analyzed": sum(len(analysis['columns']) for analysis in analyzer.results.values()),
            "files_processed": analyzer.files_processed
        }
        analyzer.run_manager.save_run_info(path, analyzer.files_processed, analysis_summary)
        
        # Print run summary
        run_summary = analyzer.run_manager.get_run_summary()
        print(f"\n{'='*80}")
        print("RUN SUMMARY")
        print(f"{'='*80}")
        print(f"Run ID: {run_summary['run_id']}")
        print(f"Run Folder: {run_summary['run_folder']}")
        print(f"Files Processed: {len(run_summary['input_files'])}")
        print(f"Output Files: {len(run_summary['output_files'])}")
        print(f"\nAll files saved to: {run_summary['run_folder']}")

if __name__ == "__main__":
    main()
