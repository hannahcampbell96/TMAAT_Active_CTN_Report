from datetime import datetime
import argparse
import requests
import json


def processArguments():
    arguments = {}
    parser = argparse.ArgumentParser(description='Supply Inputs: --token, --key, (optional): --start, --end, --flatten_pools, --campaign')
    parser.add_argument('--token', nargs=1)
    parser.add_argument('--key', nargs=1)
    parser.add_argument('--start', nargs='?', default='')
    parser.add_argument('--end', nargs='?', default='')
    parser.add_argument('--flat', nargs=1, default='y')
    parser.add_argument('--campaign', nargs=1, default='n')
    args = parser.parse_args()
    arguments['token'] = args.token[0]
    arguments['key'] = args.key[0]
    arguments['flatten_pools'] = args.flat[0].lower()
    arguments['campaign'] = args.campaign[0].lower()

    # If no value was passed for start date save De Luca's start date. That should be early enough.
    if args.start == '':
        arguments['start'] = datetime.strptime('2008-10-08', '%Y-%m-%d')
    else:
        arguments['start'] = datetime.strptime(args.start, '%Y-%m-%d')

    # If no value was passed for end date save today's date.
    if args.end == '':
        arguments['end'] = datetime.now()
    else:
        arguments['end'] = datetime.strptime(args.end, '%Y-%m-%d')
    return arguments


# This is the first time in my career I've had the opportunity to implement recursion!
def flatten_json(y, flatten_pools='n'):
    out = {}

    def flatten(x, flat_pools='n', name=''):
        if type(x) is dict:
            for a in x:
                if flat_pools == 'n' and a == 'numbers':
                    out[a] = x[a]
                else:
                    flatten(x[a], flat_pools, name + a + '.')
        elif type(x) is list:
            i = 0
            for a in x:
                flatten(a, flat_pools, name + str(i) + '.')
                i += 1
        else:
            out[name[:-1]] = x

    flatten(y, flatten_pools)
    return out


def getGroupTypeName(type_id, group_types):
    for this_type in group_types:
        if this_type['id'] == type_id:
            return this_type['name']
    return 'Unknown campaign type'


def populateGroupOwner(group_owner_id, advertisers, nextRow):
    for advertiser in advertisers:
        if group_owner_id == advertiser['id']:
            for key in advertiser:
                nextRow.update({'group_owner.' + key: advertiser[key]})
            break


# This function could probably be implemented better using recursion.
def populateBillingGroup(billing_group_id, billingGroups, nextRow):
    if 'children' in billingGroups[0]:
        l1s = billingGroups[0]['children']
        for l1 in l1s:
            if 'children' in l1:
                l2s = l1['children']
                for l2 in l2s:
                    if l2['billing_group_id'] == billing_group_id:
                        for key in l2:
                            if key == 'parent_id':
                                nextRow.update({'billing_group.parent_name': l1['billing_group_name']})
                            nextRow.update({'billing_group.' + key: l2[key]})
                        break
            elif l1['billing_group_id'] == billing_group_id:
                for key in l1:
                    if key == 'parent_id':
                        nextRow.update({'billing_group.parent_name': billingGroups[0]['billing_group_name']})
                    nextRow.update({'billing_group.' + key: l1[key]})
    else:
        for key in billingGroups[0]:
            nextRow.update({'billing_group.' + key: billingGroups[0][key]})


# def populateGroupIntegrations(group, nextRow, header):
#     response = requests.get('https://edgeapi.marchex.io/marketingedge/v5/api/groups/' + str(group['id']) + '/integrations', headers=header)
#     if response.status_code != 200:
#         print('Error retrieving Integrations for group ' + str(group['name']) + ' due to: ' + str(response.text) + '.')
#         return
#
#     Integrations = json.loads(response.text)
#     for integration in Integrations:
#         for iKey in integration:
#             if iKey == 'type' and integration[iKey] == 'GoogleAnalytics4':
#                 response = requests.get('https://edgeapi.marchex.io/marketingedge/v5/api/IntegrationConfigurations/googleAnalytics4/' + str(integration['integration_configuration_id']), headers=header)
#                 if response.status_code != 200:
#                     print('Error retrieving GA4 Integration Details for group ' + str(group['name']))
#                     continue
#
#                 GA4integration = json.loads(response.text)
#                 for ga4Key in GA4integration:
#                     nextRow.update({'group.ga4_integration.' + ga4Key: GA4integration[ga4Key]})
#                     if ga4Key == 'config_data':
#                         flat_data = flatten_json(GA4integration['config_data'])
#                         for config in flat_data:
#                             nextRow.update({'group.ga4_integration_config_data.' + config: flat_data[config]})
#             elif iKey == 'type' and integration[iKey] == 'SA360':
#                 print('Wait for Eng to create this endpoint: ' + str(integration[iKey]) + '.')


def populateGroup(group, groupTypes, nextRow, header):
    for key in group:
        nextRow.update({'group.' + key: group[key]})
        if key == 'group_type_id':
            nextRow.update({'group.type_name': getGroupTypeName(group['group_type_id'], groupTypes)})
        # if key == 'google_analytics4' and group[key] is True:
        #     populateGroupIntegrations(group, nextRow, header)


def isNumberValidToWrite(number, group_id, args):
    # Is this number in the current group?
    if group_id != number['group_id']:
        return False

    # Is this number either Active or Pending?
    if number['status'].lower() != 'active' and number['status'].lower() != 'pending':
        return False

    # Does this number have a created_datetime key and if so, is its value within the corrct range?
    if 'created_datetime' in number.keys():
        created_datetime = datetime.strptime(number['created_datetime'][:10], '%Y-%m-%d')
        if created_datetime < args['start'] or created_datetime > args['end']:
            return False

    # Numbers with too many call routes will force excel to write > max number of columns excel can accept, so don't.
    # if 'call_routes' in number.keys() and 'routes' in number['call_routes']:
    #     if len(number['call_routes']['routes']) > 5000:
    #         print('Campaign ID: ' + str(group_id) + ' has too many call routes to write to excel. Instead, check it manually.')
    #         return False
    return True


def writeNumberToRow(number, row):
    rowCount = 0
    for key in number:
        rowCount += 1
        row.update({'number.' + key: number[key]})
        if rowCount > 16000:
            print('Bailing on writing number to row.')
            return row
    return row
