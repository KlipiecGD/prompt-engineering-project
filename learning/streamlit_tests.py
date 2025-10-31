import streamlit as st
import pandas as pd
import numpy as np
import time

# 1
st.subheader('Example 1')
df = pd.DataFrame({
  'first column': [1, 2, 3, 4],
  'second column': [10, 20, 30, 40]
})

df

# 2
st.subheader('Example 2')
st.write("Here's our first attempt at using data to create a table:")
st.write(pd.DataFrame({
    'first column': [1, 2, 3, 4],
    'second column': [10, 20, 30, 40]
}))

# 3
st.subheader('Example 3')
dataframe = np.random.randn(5, 10)
st.dataframe(dataframe)

# 4
st.subheader('Example 4')
dataframe = pd.DataFrame(
    np.random.randn(10, 20),
    columns=('col %d' % i for i in range(20)))

st.dataframe(dataframe.style.highlight_max(axis=0))

# 5
st.subheader('Example 5')
dataframe = pd.DataFrame(
    np.random.randn(4, 4),
    columns=('col %d' % i for i in range(4)))
st.table(dataframe)

# 6
st.subheader('Example 6')
chart_data = pd.DataFrame(
     np.random.randn(20, 3),
     columns=['a', 'b', 'c'])

st.line_chart(chart_data)

# 7
st.subheader('Example 7')
map_data = pd.DataFrame(
    np.random.randn(100, 2) / [100, 100] + [50.68, 21.75],
    columns=['lat', 'lon'])

st.map(map_data)

# 8
st.subheader('Example 8')
x = st.slider('x')  # 👈 this is a widget
st.write(x, 'squared is', x * x)

# 9
st.subheader('Example 9')
st.text_input("Your name", key="name")

# You can access the value at any point with:
st.session_state.name

# 10
st.subheader('Example 10')
if st.checkbox('Show dataframe'):
    chart_data = pd.DataFrame(
       np.random.randn(20, 3),
       columns=['a', 'b', 'c'])

    chart_data

# 11
df = pd.DataFrame({
    'first column': [1, 2, 3, 4],
    'second column': [10, 20, 30, 40]
    })

option = st.selectbox(
    'Which number do you like best?',
     df['first column'])

'You selected: ', option

# 12
st.subheader('Example 12')
st.write("You can use st.sidebar to add a sidebar to your app.")
# Add a selectbox to the sidebar:
add_selectbox = st.sidebar.selectbox(
    'How would you like to be contacted?',
    ('Email', 'Home phone', 'Mobile phone')
)

# Add a slider to the sidebar:
add_slider = st.sidebar.slider(
    'Select a range of values',
    0.0, 100.0, (25.0, 75.0)
)

# 13
st.subheader('Example 13')
left_column, right_column = st.columns(2)
# You can use a column just like st.sidebar:
left_column.button('Press me!')

# Or even better, call Streamlit functions inside a "with" block:
with right_column:
    chosen = st.radio(
        'Sorting hat',
        ("Gryffindor", "Ravenclaw", "Hufflepuff", "Slytherin"))
    st.write(f"You are in {chosen} house!")

# 14
st.subheader('Example 14')
'Starting a long computation...'

# Add a placeholder
latest_iteration = st.empty()
bar = st.progress(0)

for i in range(100):
  # Update the progress bar with each iteration.
  latest_iteration.text(f'Iteration {i+1}')
  bar.progress(i + 1)
  time.sleep(0.1)

'...and now we\'re done!'