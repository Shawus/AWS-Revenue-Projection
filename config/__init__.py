import yaml
import os

config_file_path = os.path.join(os.path.dirname(__file__), 'config.yaml')

with open(config_file_path, 'r', encoding='utf-8') as file:
    config = yaml.safe_load(file)