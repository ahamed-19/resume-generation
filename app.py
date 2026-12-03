
import streamlit as st

# Page configuration
st.set_page_config(
    page_title="AI Resume Generator",
    page_icon="📄",
    layout="wide"
)

# Application title
st.title("AI-Powered Resume & Cover Letter Generator")

st.write(
    "Create professional resumes and personalized "
    "cover letters using Generative AI."
)

st.divider()

# User information
st.header("Personal Information")

with st.form("resume_form"):

    name = st.text_input("Full Name")
    email = st.text_input("Email Address")
    phone = st.text_input("Phone Number")

    education = st.text_area("Educational Background")

    skills = st.text_area("Technical Skills")

    projects = st.text_area("Projects")

    experience = st.text_area("Work Experience")

    job_role = st.text_input("Target Job Role")

    submitted = st.form_submit_button(
        "Submit Information"
    )

    if submitted:

        if not name or not email:
            st.error("Please enter your name and email.")

        else:
            st.success("Information submitted successfully!")

            st.write("### Your Details")
            st.write("Name:", name)
            st.write("Email:", email)
            st.write("Target Role:", job_role)
