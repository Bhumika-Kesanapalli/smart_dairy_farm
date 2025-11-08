import joblib
temp_model = joblib.load('rf_temp_model.pkl')
hum_model = joblib.load('rf_hum_model.pkl')
print(temp_model)
print(hum_model)
