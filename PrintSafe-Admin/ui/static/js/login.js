// static/login.js

document.addEventListener('DOMContentLoaded', function() {
    const form = document.getElementById('admin-login-form');
    const shopIdInput = document.getElementById('shop_id');
    const passwordInput = document.getElementById('password');

    if (form) {
        form.addEventListener('submit', function(e) {
            
            const shopId = shopIdInput.value.trim();
            const password = passwordInput.value.trim();

            // 1. Enforce 5-character length for Shop ID
            if (shopId.length !== 5) {
                console.error("Shop ID must be exactly 5 characters long.");
                alert("Error: Shop ID must be exactly 5 characters long.");
                e.preventDefault(); // Stop form submission
                return;
            }

            // 2. Check for empty fields (general validation)
            if (shopId === "" || password === "") {
                console.error("Authentication Error: Both fields are required.");
                // We keep this check, although HTML 'required' handles it.
                // e.preventDefault(); 
            }
            
        });
    }
});