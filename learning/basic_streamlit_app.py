import streamlit as st
import matplotlib.pyplot as plt
import numpy as np

# App title and description
st.title("Sigmoid Function with Adjustable Threshold")

with st.sidebar:
    st.header("Sidebar Controls")
    st.markdown("Use the slider below to adjust the threshold value for the sigmoid function.")

# Threshold slider in two columns
col1, col2 = st.columns(2)
with col1:
    threshold = st.slider("Select a :red[threshold value]", 0, 100, 50, step=1) / 100
with col2:
    st.metric(label="Current Threshold", value=f"{threshold:.2f}")

# Define sigmoid
def sigmoid(z):
    return 1 / (1 + np.exp(-z))

# Generate sigmoid values
x = np.linspace(-10, 10, 400)
y = sigmoid(x)

# Find closest x to selected threshold
idx = (np.abs(y - threshold)).argmin()
x_threshold = x[idx]

# Plot setup
fig, ax = plt.subplots(figsize=(8, 5))
ax.plot(x, y, label="Sigmoid(x)", color="blue")
ax.axhline(threshold, color="red", linestyle="--", label=f"Threshold = {threshold:.2f}")
ax.axvline(x_threshold, color="green", linestyle="--", label=f"x ≈ {x_threshold:.2f}")

# Highlight intersection point
ax.scatter(x_threshold, threshold, color="black", zorder=5)

ax.set_xlabel("x")
ax.set_ylabel("Sigmoid(x)")
ax.set_title("Sigmoid Function with Selected Threshold")
ax.legend()
ax.grid(True)

# Show plot
st.pyplot(fig)

# Display computed information
st.info(f"For threshold = **{threshold:.2f}**, the corresponding x ≈ **{x_threshold:.2f}**.")
