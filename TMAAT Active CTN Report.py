import pandas as pd
from getEntities import *
from subRoutines import *

start_time = str(datetime.today().strftime('%H-%M-%S'))
# print('Testing Git')
# Collect all Marketing Edge Entities from APIs using threads 'cuz it's faster.

args = processArguments()
header = {'Accept': 'text/plain', 'Content-Type': 'application/json', 'x-organization-token': args['token'], 'subscription-key': args['key']}

# Grab the ME Entities from the DB and print to the screen what we found.
entities = useThreadsToCollectEntities(header)
for key in entities:
    if key == 'billinggroups':
        continue
    print(entities['billinggroups'][0]['billing_group_name'] + ' has ' + str(len(entities[key])) + ' ' + key + '.')

def getTerminationNumber(number):
    try:
        call_routes = number.get('call_routes', {})
        route_type = call_routes.get('route_type', '')

        # Handle TimeOfDay and other multi-route types
        if route_type == 'TimeOfDay' or 'routes' in call_routes:
            routes = call_routes.get('routes', [])
            for route in routes:
                # Check for "default" or "is_default" flags
                if route.get('default') is True or route.get('is_default') is True:
                    return route.get('termination_number', '')
            # Fallback to the first route in the list if no default is marked
            if routes:
                return routes[0].get('termination_number', '')

        # Standard single route
        route = call_routes.get('route', {})
        return route.get('termination_number', '')
    except Exception:
        return ''

# Loop through all groups and store what we found in [data]
data = []
for group in entities['Groups']:

    # Only print active groups.
    if group['status'].lower() != 'active':
        continue
    rowWithoutNumbers = {}

    # Every group has a billing group.
    populateBillingGroup(group['billing_group_id'], entities['billinggroups'], rowWithoutNumbers)

    # But group_owners are optional.
    if 'group_owner_id' in group:
        populateGroupOwner(group['group_owner_id'], entities['GroupOwners'], rowWithoutNumbers)

    for key in group:
        rowWithoutNumbers.update({'group.' + key: group[key]})

    # Populate CTNs from Pools or Numbers based on group['dni_type']
    CTNs = entities['numberpools'] if group['dni_type'].lower() == 'session' else entities['numbers']
    validNumberCount = 0
    for number in CTNs:
        # Validate if each number in the CTNs is valid to write. Is it for this group, is it active?
        if isNumberValidToWrite(number, group['id'], args) is False:
            continue

        validNumberCount += 1
        # Max number of rows excel will accept: 16384
        flattened = flatten_json(number, args['flatten_pools'])

        # Ensure forwarding number is always captured correctly
        flattened['call_routes.route.termination_number'] = getTerminationNumber(number)

        # This block replaces the row above to write each number pool to a new row:
        if group['dni_type'].lower() == 'session':
            pool_numbers = number.get('numbers', [])  # grab BEFORE flattening
            pool_created = number.get('created_datetime', '') or group.get('created_datetime', '')
            flattened = flatten_json(number, args['flatten_pools'])
            for pool_number in pool_numbers:
                row = flattened.copy()
                row['phone_number'] = pool_number.get('phone_number', '')
                row['id'] = pool_number.get('id', '')
                if pool_created:  # only set if the value actually exists
                    row['created_datetime'] = pool_created
                data.append(writeNumberToRow(row, rowWithoutNumbers.copy()))
        else:
            data.append(writeNumberToRow(flattened, rowWithoutNumbers.copy()))

    # If the user specified they want campaigns without numbers, print them now. These campaigns will have
    # completed the number in CTNs loop above with a validNumberCount == 0
    if args['campaign'] == 'y' and validNumberCount == 0:
        data.append(rowWithoutNumbers)

if len(data):
    df = pd.DataFrame(data)

    # Convert created_datetime to a date only format
    if 'number.created_datetime' in df.columns:
        df['number.created_datetime'] = pd.to_datetime(df['number.created_datetime'], errors='coerce').dt.date

    # Create a copy of the group_owner.client_id column with a unique temporary name
    if 'group_owner.client_id' in df.columns:
        df['group_owner.client_id_copy'] = df['group_owner.client_id']

    column_mapping = {
        'group.id':'campaign_id',
        'group_owner.name':'account_name',
        'group_owner.client_id':'Account ID',
        'group_owner.id':'Advertiser ID',
        'group_owner.client_id_copy':'group_id',
        'group.name':'campaign_name',
        'number.created_datetime':'activated',
        'number.call_routes.route.termination_number':'fwdno',
        'group.custom_text_1':'Franchise number',
        'number.phone_number':'Call Tracking number',
        'billing_group.billing_group_name':'Program Number',
        # These columns are only used for validation
        'group.dni_type': 'DNI Type',
        'number.status': 'Status',
        'number.call_routes.route_type': 'Route Type'
    }

    # Only keep columns that actually exist in the data (avoids errors if a column is missing)
    existing_columns = [col for col in column_mapping.keys() if col in df.columns]
    OutputFile = df[existing_columns].rename(columns=column_mapping)

    OutputFile.to_excel('Audit_'+entities['billinggroups'][0]['billing_group_name']+'_start_'+start_time+'.xlsx', index=False)
