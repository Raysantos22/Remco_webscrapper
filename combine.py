import os
import pandas as pd
from datetime import datetime

date_str = datetime.today().strftime("%Y%m%d")

folder_path = f'./{date_str}'  # Change this to your folder path

# List to hold dataframes
df_list = []

# Loop through each file in the folder
for filename in os.listdir(folder_path):
    if filename.endswith('.csv'):
        file_path = os.path.join(folder_path, filename)
        df = pd.read_csv(file_path, header=None, names=["BuyId"])
        df_list.append(df)

# Combine all dataframes
combined_df = pd.concat(df_list, ignore_index=True)

# Save to new CSV
combined_df.to_csv(f'combined_output_{date_str}.csv', index=False)

print(f"Combined CSV saved as 'combined_output_{date_str}.csv'")
