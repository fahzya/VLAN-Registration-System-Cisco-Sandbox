"""
Test script for Employee CRUD API
Run this after starting the Flask server to test all endpoints
"""

import requests
import json

# Base URL for the API
BASE_URL = "http://localhost:8000"

def test_api():
    print("Testing Employee CRUD API")
    print("=" * 50)
    
    # Test Health Check
    print("1. Testing Health Check...")
    response = requests.get(f"{BASE_URL}/health")
    print(f"Status: {response.status_code}")
    print(f"Response: {response.json()}")
    print()
    
    # Test GET all employees (should have sample data)
    print("2. Testing GET all employees...")
    response = requests.get(f"{BASE_URL}/employees")
    print(f"Status: {response.status_code}")
    employees_data = response.json()
    print(f"Total employees: {employees_data['total']}")
    print()
    
    # Test CREATE new employee
    print("3. Testing CREATE new employee...")
    new_employee = {
        "name": "Alice Cooper",
        "email": "alice.cooper@example.com",
        "position": "Data Scientist",
        "salary": 90000
    }
    response = requests.post(f"{BASE_URL}/employees", json=new_employee)
    print(f"Status: {response.status_code}")
    created_employee = response.json()
    print(f"Created employee: {created_employee}")
    
    if response.status_code == 201:
        employee_id = created_employee['employee']['id']
        print(f"New employee ID: {employee_id}")
        
        # Test GET single employee
        print("\n4. Testing GET single employee...")
        response = requests.get(f"{BASE_URL}/employees/{employee_id}")
        print(f"Status: {response.status_code}")
        print(f"Employee: {response.json()}")
        
        # Test UPDATE employee
        print("\n5. Testing UPDATE employee...")
        update_data = {
            "salary": 95000,
            "position": "Senior Data Scientist"
        }
        response = requests.put(f"{BASE_URL}/employees/{employee_id}", json=update_data)
        print(f"Status: {response.status_code}")
        print(f"Updated employee: {response.json()}")
        
        # Test DELETE employee
        print("\n6. Testing DELETE employee...")
        response = requests.delete(f"{BASE_URL}/employees/{employee_id}")
        print(f"Status: {response.status_code}")
        print(f"Response: {response.json()}")
        
        # Verify deletion
        print("\n7. Verifying deletion...")
        response = requests.get(f"{BASE_URL}/employees/{employee_id}")
        print(f"Status: {response.status_code}")
        print(f"Response: {response.json()}")
    
    print("\nAPI testing completed!")

if __name__ == "__main__":
    try:
        test_api()
    except requests.exceptions.ConnectionError:
        print("Error: Could not connect to the API. Make sure the Flask server is running on localhost:5000")
    except Exception as e:
        print(f"Error occurred: {e}")