#include <ARQCore/messaging_service_interface.h>

#include <ARQUtils/error.h>

namespace ARQ
{

class DefaultSubscriptionHandler : public ISubscriptionHandler
{
public:
	DefaultSubscriptionHandler( MessageCallbackFunc msgCallback, const std::string_view description, const SubscriptionOptions options )
		: m_msgCallback( std::move( msgCallback ) )
		, m_description( description )
		, m_options( options )
	{}

	void onMsg( Message&& msg ) override
	{
		m_msgCallback( std::move( msg ) );
	}

	std::string_view getDesc() const override
	{
		return m_description;
	}

	SubscriptionOptions getSubOptions() const override
	{ 
		return m_options;
	}

private:
	MessageCallbackFunc m_msgCallback;
	std::string         m_description;
	SubscriptionOptions m_options;
};

std::unique_ptr<ISubscription> IMessagingService::subscribe( const std::string_view topicPattern, MessageCallbackFunc msgCallback, const std::string_view subDescription, const SubscriptionOptions options /*= SubscriptionOptions::DEFAULT*/ )
{
	if( !msgCallback )
		throw ARQException( "IMessagingService::subscribe() called with a null msgCallback function" );

	auto subHandler = std::make_shared<DefaultSubscriptionHandler>( std::move( msgCallback ), subDescription, options );
	return subscribe( topicPattern, subHandler );
}

}
