
# This script reads our CSV, fills the Variants table, and creates a job for each variant in the SpecJob table.

import pandas as pd
from sqlmodel import Session, select
from models import Variants, SpecJob, SpecStatus
from database import engine, get_session, create_db_and_tables 


# The name of the spec we are looking for in this CSV
SPEC_TO_FIND = "ground_clearance"
CSV_FILE_PATH = "Ground Clearance.csv"


def load_data_from_csv():
    """
    Reads the CSV, populates the Variants table, and creates
    SpecJobs for each variant to find the SPEC_TO_FIND.
    """
    print(f"Starting data load from '{CSV_FILE_PATH}'...")
    
    try:
        df = pd.read_csv(CSV_FILE_PATH)
    except FileNotFoundError:
        print(f"ERROR: CSV file not found at '{CSV_FILE_PATH}'")
        return
    except Exception as e:
        print(f"ERROR: Could not read CSV file. {e}")
        return

    # --- Handle Merged Cells ---
    # CSVs exported from Excel often have merged cells, showing 'NaN'
    # We forward-fill the 'Model Name' to apply it to all its variants.
    if 'Model Name' in df.columns:
        df['Model Name'] = df['Model Name'].ffill()
    else:
        print("ERROR: 'Model Name' column not found in CSV.")
        return

    if 'Variant' not in df.columns:
        print("ERROR: 'Variant' column not found in CSV.")
        return
        
    # Drop any rows where 'Variant' is still missing (e.g., empty rows)
    df = df.dropna(subset=['Variant'])

    print(f"Found {len(df)} total variants to process.")

    # Use our database session manager
    with get_session() as session:
        
        variants_created = 0
        jobs_created = 0
        jobs_skipped = 0

        # Iterate over every row in the CSV
        for index, row in df.iterrows():
            model_name = row['Model Name']
            variant_name = row['Variant']

            # --- 1. Find or Create the Variant (Product) ---
            
            # Check if this exact variant already exists in the database
            statement = select(Variants).where(
                Variants.model_name == model_name,
                Variants.variant_name == variant_name
            )
            existing_variant = session.exec(statement).first()

            if existing_variant:
                variant = existing_variant
            else:
                # Not found, so create a new one
                variant = Variants(
                    model_name=model_name,
                    variant_name=variant_name
                )
                session.add(variant)
                session.commit()  # Commit to get the new variant_id
                session.refresh(variant) # Refresh to get the ID
                variants_created += 1
            
            # --- 2. Create the SpecJob (To-Do Item) ---
            
            # Check if a job for this *spec* and *variant* already exists
            statement = select(SpecJob).where(
                SpecJob.variant_id == variant.variant_id,
                SpecJob.spec_name == SPEC_TO_FIND
            )
            existing_job = session.exec(statement).first()
            
            if existing_job:
                # A job for this already exists, so we skip it.
                jobs_skipped += 1
            else:
                # No job exists, so create a new one
                new_job = SpecJob(
                    spec_name=SPEC_TO_FIND,
                    variant_id=variant.variant_id,
                    spec_status=SpecStatus.PENDING # Set its status to Pending
                )
                session.add(new_job)
                jobs_created += 1

        # Commit all the new jobs at the end
        session.commit()

    print("\n--- Data Load Summary ---")
    print(f"New Variants (Products) added: {variants_created}")
    print(f"New SpecJobs (To-Dos) created: {jobs_created}")
    print(f"SpecJobs skipped (already exist): {jobs_skipped}")
    print("----------------------------")
    print("Database is now populated with work.")


if __name__ == "__main__":
    # This allows us to run `python load_data.py` from the terminal
    load_data_from_csv()
    