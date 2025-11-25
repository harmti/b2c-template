# Using same project as staging initially (see plans/infrastructure-as-code.md for migration path)
project_id  = "ethereal-anvil-459212-h3"
region      = "europe-west1"
environment = "production"

# Cost-optimized scaling (identical to staging, scale up when needed)
cloud_run_max_instances = 40 # Match staging exactly
